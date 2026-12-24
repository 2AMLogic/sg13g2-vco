#!/usr/bin/env python3
"""check_decks.py -- fail unless every deck it is given carries the sanctioned varactor overlay (issue #628).

A deck passes when all three hold for its include closure (the deck plus every file it .includes or .libs by a
relative path, which is what klt stages with the deck):

  1. no non-comment line names the PDK's `sg13_hv_svaricap`. An instance left there reads the stock `dsubw` card
     (`vj = 0.1`) from $PDK_ROOT on the runner, at any temperature, and the deck shows no `dsubw` text to tell by;
  2. every diode `.model` card in the closure is exactly the line sim/tools/svaricap_overlay.py prints
     (`.model dsubw d ... vj = 0.3357 ...`, no `tnom`). The line is compared as text, so the stage-2
     `tnom = 125` card, a `vj = 0.1` card and any other hand-written card are each refused;
  3. the deck instantiates, at top level, a subckt that the closure defines exactly once and whose body holds that
     card. That is how the overlaid model reaches the runner with the deck.

Each argument is a deck, or a klt request JSON (its `netlist`, or every `decks[]` entry). A request's paths are read
relative to the request file; a deck's relative includes relative to the deck.

Usage: check_decks.py [--quiet] DECK_OR_REQUEST ...
Prints one PASS or FAIL line per deck, with every reason a failed deck failed. Exit 1 if any deck failed.
"""
import argparse, json, os, re, sys
from importlib import util as importlib_util

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAY_PY = os.path.normpath(os.path.join(HERE, "..", "..", "..", "tools", "svaricap_overlay.py"))
PDK_VARACTOR = "sg13_hv_svaricap"


def overlay_module():
    spec = importlib_util.spec_from_file_location("svaricap_overlay", OVERLAY_PY)
    module = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def closure(deck):
    """Every non-comment line of the deck and of its relative include closure, as (path, number, text); then the
    files that a relative .include/.lib names but that are not there."""
    lines, missing, seen = [], [], []

    def walk(path):
        if path in seen:
            return
        seen.append(path)
        with open(path) as f:
            for n, line in enumerate(f, 1):
                text = line.strip()
                if not text or text.startswith("*"):
                    continue
                lines.append((path, n, text))
                m = re.match(r"^\.(?:include|lib)\s+(.+)$", text, re.I)
                if not m:
                    continue
                target = re.match(r"^\"([^\"]*)\"|^(\S+)", m.group(1).strip())
                target = target.group(1) or target.group(2)
                if "$" in target or os.path.isabs(target):
                    continue                       # the PDK's own libraries, read on the runner
                resolved = os.path.normpath(os.path.join(os.path.dirname(path), target))
                if os.path.isfile(resolved):
                    walk(resolved)
                elif resolved not in missing:
                    missing.append(resolved)

    walk(deck)
    return lines, missing


def positional(tokens):
    """The tokens that are neither `key=value` nor the value after a spaced `=`: node names and the subckt name."""
    out, skip = [], False
    for t in tokens:
        if skip:
            skip = False
        elif t == "=":
            skip = True
        elif "=" not in t:
            out.append(t)
    return out


def check(deck, card):
    """(ok, reasons, summary) for one deck, against `card`, the overlaid `.model dsubw d ...` line."""
    lines, missing = closure(deck)
    base = os.path.dirname(os.path.abspath(deck))

    def show(path):                     # relative to the deck when it is beside it, absolute otherwise
        rel = os.path.relpath(os.path.abspath(path), base)
        return path if rel.startswith("..") else rel

    where = lambda p, n: "%s:%d" % (show(p), n)
    reasons = ["%s: not staged with the deck" % show(m) for m in missing]
    stock = [(p, n) for p, n, t in lines if PDK_VARACTOR in t.split()]
    if stock:
        reasons.append("%d line(s) name %s, which reads the stock card from $PDK_ROOT (first at %s)"
                       % (len(stock), PDK_VARACTOR, where(*stock[0])))
    for p, n, t in lines:
        if not re.match(r"^\.model\s+\S+\s+d\b", t, re.I) or t == card:
            continue
        wrong = [w for hit, w in ((r"\bvj\s*=\s*0\.1\b", "vj = 0.1"), (r"\btnom\s*=", "a tnom override")) if re.search(hit, t)]
        reasons.append("%s: dsubw card %s" % (where(p, n), "carries " + " and ".join(wrong) if wrong else "is not the overlay card"))
    # which closure-defined subckts hold the card, and which subckts the deck instantiates at top level
    defined, holds, top, stack = {}, set(), [], []
    for p, n, t in lines:
        m = re.match(r"^\.subckt\s+(\S+)", t, re.I)
        if m:
            name = m.group(1).lower()
            defined[name] = defined.get(name, 0) + 1
            stack.append(name)
        elif re.match(r"^\.ends\b", t, re.I):
            if stack:
                stack.pop()
        elif t == card:
            if stack:
                holds.add(stack[-1])
        elif not stack and not t.startswith(".") and not t.startswith("+"):
            names = positional(t.split())[1:]
            if names:
                top.append(names[-1].lower())
    used = sorted(set(top) & holds)
    if not used:
        reasons.append("no top-level instance on a subckt of this closure that holds the overlay card: "
                       "the overlaid model does not reach the runner")
    elif any(defined[s] != 1 for s in used):
        reasons.append("an overlaid subckt is defined more than once in the closure")
    count = sum(top.count(s) for s in used)
    return not reasons, reasons, "%d on %s" % (count, "/".join(used) or "-")


def decks_of(argument):
    """The decks an argument names: itself, or the netlist / decks[] entries of a klt request JSON."""
    if not argument.lower().endswith(".json"):
        return [argument]
    with open(argument) as f:
        req = json.load(f)
    base = os.path.dirname(os.path.abspath(argument))
    if "netlist" in req:
        return [os.path.join(base, req["netlist"])]
    if "decks" in req:
        return [os.path.join(base, d["deck"]) for d in req["decks"]]
    sys.exit("check_decks.py: %s is neither a deck nor a klt request" % argument)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quiet", action="store_true", help="print FAIL lines only")
    ap.add_argument("decks", nargs="+")
    a = ap.parse_args(argv)
    card = overlay_module().overlaid_card()
    bad = 0
    for argument in a.decks:
        for deck in decks_of(argument):
            ok, reasons, summary = check(deck, card)
            if ok and a.quiet:
                continue
            print("%s %s%s" % ("PASS" if ok else "FAIL", deck, " (%s)" % summary if ok else ": " + "; ".join(reasons)))
            bad += not ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
