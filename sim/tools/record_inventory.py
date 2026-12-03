"""Shared request/report inventory for the tank A/B record analyzers
(issues #166, #462 and #470).

A record directory (as written by run_tank_ab.sh / run_stub_ab.sh) holds
two inventories:

  reports/<name>.json        one returned klt sim report per submitted unit
  decks/<name>.request.json  that unit's requested process x temperature matrix

Discovery is the UNION of the two (#462): a unit whose report never came
back still exists as a request, and each of its requested corners must get
an explicit NO-REPORT coverage outcome -- a requested corner may never
silently disappear from the coverage CSV.

Reading a discovered report is shared as well (#523, read_report): one that
cannot be opened or decoded is that unit's NO-REPORT outcome, routed through
no_report_coverage like a report that never came back, so one bad file never
aborts the analysis of every other unit.

A unit whose report DID come back carries the same request-status decision
(#470): an absent or unreadable request gets exactly one request-level
coverage entry per returned report, decided here (request_coverage) and
applied by each consumer once per report, never inside its corner loop --
an empty report must not be able to skip it.

Per-report reduction (#502): the corner validation (validate_corner,
corner_key), the coverage-row tracking (Coverage, GAP_OUTCOMES) and the
per-report corner reduction (reduce_report) are shared here as well.  For
each corner of a returned report, reduce_report emits one normalized
record and its coverage entry: the experiment-specific CSV formatting,
units and the delta/tuning reductions stay local to each consumer, so the
#166 per-corner isolation ("one bad corner must not stop the others")
holds for both entry points from one place.

The two consumers (../bn-substrate-tank/analyze.py and
../tank-stub-load/analyze.py) share this module; they run under
`python3 -I` (isolated mode), so they load it by path with
importlib.util -- the same way make_requests.py loads svaricap_overlay.py.
"""
import glob, json, math, os


def isnum(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def fmt_t(t):
    return int(t) if float(t).is_integer() else t


def split_name(name):
    parts = name.split("__")
    return (parts[0], parts[1]) if len(parts) == 2 else (name, "")


# Coverage outcomes that are gaps: --strict turns any of them into exit 2.
GAP_OUTCOMES = ("NO-REPORT", "MISSING-CORNER", "DUPLICATE-CORNER", "UNEXPECTED-CORNER",
                "COVERAGE-UNCHECKED", "REQUEST-UNREADABLE", "INVALID",
                "EMPTY-INVENTORY")


class Coverage:
    """The coverage CSV rows of one analysis (variant, point, process,
    temp_c, outcome, detail) and whether any gap outcome was recorded."""

    def __init__(self):
        self.rows = []
        self.gap = False

    def add(self, variant, point, process, temp, outcome, detail=""):
        self.rows.append(dict(variant=variant, point=point, process=process, temp_c=temp,
                              outcome=outcome, detail=detail))
        if outcome in GAP_OUTCOMES:
            self.gap = True


def expected_corners(rec, name):
    """(set of (process, float temp), None) from decks/<name>.request.json.

    Returns (None, None) when the request file is absent (legacy record) and
    (None, why) when it is present but unreadable or malformed."""
    p = os.path.join(rec, "decks", name + ".request.json")
    if not os.path.exists(p):
        return None, None
    try:
        with open(p) as fh:
            cs = json.load(fh)["corners"]
        procs = [x["name"] for x in cs["process"]]
        temps = list(cs["temperature_c"])
        if not procs or not temps:
            raise ValueError("empty corner list")
        if not all(isinstance(pr, str) for pr in procs):
            raise ValueError("non-string process name")
        if not all(isnum(t) for t in temps):
            raise ValueError("non-numeric or non-finite temperature")
        return {(pr, float(t)) for pr in procs for t in temps}, None
    except Exception as e:
        return None, "request unreadable: %s" % type(e).__name__


def discover(rec):
    """Sorted union of unit names from reports/*.json and
    decks/*.request.json: every unit that was requested or returned.
    Empty when the record holds neither (the caller's EMPTY-INVENTORY)."""
    names = set()
    for p in glob.glob(os.path.join(rec, "reports", "*.json")):
        names.add(os.path.basename(p)[:-5])
    for p in glob.glob(os.path.join(rec, "decks", "*.request.json")):
        names.add(os.path.basename(p)[:-len(".request.json")])
    return sorted(names)


def read_report(rec, name):
    """Open and JSON-decode reports/<name>.json -- the one read step between
    discovery and reduction, shared by both entry points (issue #523), so a
    discovered report that cannot be opened is one unit's NO-REPORT outcome
    and never an aborted analysis.

    Returns (d, why).  why is None once the file was read and decoded: d is
    then the decoded object of whatever JSON type (None for a blank file)
    and each caller applies its own object checks to it.  Otherwise d is
    None and why names the failure, which the caller maps to its own
    NO-REPORT coverage detail: "absent" (no report file), "unreadable" (it
    exists but could not be opened or read: OSError, e.g. a directory or a
    permission denial in its place) or "not-json" (malformed or non-text
    input, or nesting beyond the JSON decoder's recursion limit)."""
    p = os.path.join(rec, "reports", name + ".json")
    if not os.path.exists(p):
        return None, "absent"
    try:
        with open(p) as fh:
            txt = fh.read()
        return (json.loads(txt) if txt.strip() else None), None
    except OSError:
        return None, "unreadable"
    except (ValueError, RecursionError):
        return None, "not-json"


def no_report_coverage(rec, name, why):
    """Coverage entries for a unit with no usable report: a REQUEST-UNREADABLE
    entry when its request file is present but unreadable, then one NO-REPORT
    entry per requested corner (a single blank NO-REPORT entry for a legacy
    unit with no request file).

    Returns (variant, point, [(process, temp, outcome, detail), ...]); the
    caller maps the entries into its own coverage CSV format."""
    variant, point = split_name(name)
    exp, req_err = expected_corners(rec, name)
    entries = []
    if req_err:
        entries.append(("", "", "REQUEST-UNREADABLE", req_err))
    if exp is None:
        entries.append(("", "", "NO-REPORT", why))
    else:
        for pr, t in sorted(exp):
            entries.append((pr, fmt_t(t), "NO-REPORT", why))
    return variant, point, entries


def request_coverage(name, exp, req_err):
    """Request-level coverage entries for a unit whose report came back,
    from its request state as returned by expected_corners (issue #470).

    The consumer applies them once per returned report, whatever its corner
    list: one REQUEST-UNREADABLE entry when the request file is present but
    unreadable, one COVERAGE-UNCHECKED entry when it is absent (legacy
    record) and none when it is readable -- a readable request is covered by
    the consumer's per-corner entries and MISSING-CORNER rows.

    Returns [(process, temp, outcome, detail), ...] with blank process and
    temp; the caller maps the entries into its own coverage CSV format."""
    if req_err:
        return [("", "", "REQUEST-UNREADABLE", req_err)]
    if exp is None:
        return [("", "", "COVERAGE-UNCHECKED", "no decks/%s.request.json" % name)]
    return []


def validate_corner(m):
    """m: measurement name -> value of a passing corner.  Returns
    (ok, reason, q) for the phase-bandwidth Q f0/(f_m45-f_p45): f0, f_p45,
    f_m45 and zpk must be finite real numbers (not bool), positive and
    ordered f_p45 < f0 < f_m45, with a finite positive Q."""
    for k in ("f0", "f_p45", "f_m45", "zpk"):
        if m.get(k) is None:
            return False, "missing " + k, None
        if not isnum(m[k]):
            return False, "non-numeric or non-finite " + k, None
        if m[k] <= 0:
            return False, "non-positive " + k, None
    if not (m["f_p45"] < m["f0"] < m["f_m45"]):
        return False, "violates f_p45 < f0 < f_m45", None
    q = m["f0"] / (m["f_m45"] - m["f_p45"])
    if not (isnum(q) and q > 0):
        return False, "invalid Q", None
    return True, "", q


def corner_key(c):
    """(process, float temp) for a well-formed corner dict, else None."""
    if not isinstance(c, dict):
        return None
    proc, temp = c.get("process"), c.get("temperature_c")
    if not isinstance(proc, str) or not isnum(temp):
        return None
    return (proc, float(temp))


def job_id(d):
    """The batch job id of a returned report, or None.  environment and
    environment.remote may be absent or not objects (never an
    AttributeError)."""
    env = d.get("environment")
    remote = env.get("remote") if isinstance(env, dict) else None
    return remote.get("job_id") if isinstance(remote, dict) else None


def cell_values(rec, name):
    """(mos, vctrl, error) from decks/<name>.cell.json: a present but bad
    cell gives its mos/vctrl and "bad cell.json values", an unreadable one
    gives blanks and "cell.json unreadable" (None: no error)."""
    try:
        with open(os.path.join(rec, "decks", name + ".cell.json")) as fh:
            cell = json.load(fh)
        mos, vctrl = cell["mos"], cell["vctrl"]
        return mos, vctrl, None if isnum(vctrl) and isinstance(mos, str) else "bad cell.json values"
    except Exception:
        return "", "", "cell.json unreadable"


def reduce_report(rec, name, d, coverage, missing_detail=""):
    """Reduce one returned report into normalized per-corner records
    (issue #502), adding its coverage entries to `coverage`.

    Each corner of d["corners"] yields exactly one record, in report order:
    kind "corner" (a well-formed corner: status ok / DUPLICATE-CORNER /
    UNEXPECTED-CORNER / NO-VALUE (...), with f0, q and zpk when ok and zpk
    whenever it is a finite number), kind "invalid" (a malformed corner: not
    an object, process not a string or temperature not a finite number:
    status NO-VALUE (malformed corner: ...)) or kind "error" (its reduction
    raised: status NO-VALUE (error: <Type>) with a blank corner identity and
    job -- one bad corner must not stop the others).  Every record carries
    mos, vctrl_v and job of the unit, the corner identity (process, temp --
    raw, blank when unknown) and ok, True only for a reduced valid corner.

    The request-level coverage entries (request_coverage) follow once per
    report, then one MISSING-CORNER entry per requested corner absent from
    the report, with `missing_detail`.  Returns the records."""
    variant, point = split_name(name)
    mos, vctrl, cell_err = cell_values(rec, name)
    job = job_id(d)
    exp, req_err = expected_corners(rec, name)
    corners = d.get("corners", [])
    if not isinstance(corners, list):
        corners = []
    # corner_key only ever returns None or a (str, finite float) tuple, so the
    # counting below cannot raise on odd input (unhashable process etc.).
    keys = [corner_key(c) for c in corners]
    seen = {}
    for k in keys:
        if k is not None:
            seen[k] = seen.get(k, 0) + 1
    out = []
    for c, k in zip(corners, keys):
        try:
            proc = c.get("process", "") if isinstance(c, dict) else ""
            temp = c.get("temperature_c", "") if isinstance(c, dict) else ""
            if k is None:
                # only echo scalar identifiers; never write NaN/inf/lists to CSV
                proc = proc if isinstance(proc, str) else ""
                temp = temp if isnum(temp) else ""
                why = "malformed corner"
                if isinstance(c, dict):
                    if not isinstance(c.get("process"), str):
                        why = "malformed corner: process not a string"
                    else:
                        why = "malformed corner: temperature not a finite number"
                out.append(dict(kind="invalid", mos=mos, vctrl_v=vctrl, job=job, process=proc,
                                temp=temp, status="NO-VALUE (%s)" % why, ok=False,
                                f0=None, q=None, zpk=None))
                coverage.add(variant, point, proc, temp, "INVALID", why)
                continue
            m = {}
            for x in c.get("measurements", []) if isinstance(c.get("measurements"), list) else []:
                if isinstance(x, dict) and "name" in x:
                    m[x["name"]] = x.get("value")
            diag = "; ".join(str(x.get("message", ""))[:60] for x in (c.get("diagnostics") or [])[:1]
                             if isinstance(x, dict)) if isinstance(c.get("diagnostics"), list) else ""
            passed = c.get("status") == "pass"
            ok, reason, q = validate_corner(m) if passed else (False, "", None)
            invalid_pass = passed and not ok
            if passed and ok and cell_err:
                ok, reason = False, cell_err
                invalid_pass = True
            outcome_detail = reason
            if seen[k] > 1:
                status, ok = "DUPLICATE-CORNER", False
                coverage.add(variant, point, proc, temp, "DUPLICATE-CORNER", "appears %d times" % seen[k])
            elif exp is not None and k not in exp:
                status, ok = "UNEXPECTED-CORNER", False
                coverage.add(variant, point, proc, temp, "UNEXPECTED-CORNER", "not in request")
            else:
                if ok:
                    status = "ok"
                elif invalid_pass:
                    status = "NO-VALUE (%s)" % reason
                else:
                    status = "NO-VALUE (" + diag + ")"
                if invalid_pass:
                    coverage.add(variant, point, proc, temp, "INVALID", outcome_detail)
                elif exp is not None:
                    coverage.add(variant, point, proc, temp, "ok" if ok else "NO-VALUE", outcome_detail or diag)
            zpk = m.get("zpk")
            out.append(dict(kind="corner", mos=mos, vctrl_v=vctrl, job=job, process=proc, temp=temp,
                            status=status, ok=ok, f0=m["f0"] if ok else None, q=q if ok else None,
                            zpk=zpk if isnum(zpk) else None))
        except Exception as e:  # one bad corner must not stop the others
            out.append(dict(kind="error", mos=mos, vctrl_v=vctrl, job="", process="", temp="",
                            status="NO-VALUE (error: %s)" % type(e).__name__, ok=False,
                            f0=None, q=None, zpk=None))
            coverage.add(variant, point, "", "", "INVALID", "error: %s" % type(e).__name__)
    for pr, t, outcome, detail in request_coverage(name, exp, req_err):
        coverage.add(variant, point, pr, t, outcome, detail)
    if exp is not None:
        for pr, t in sorted(exp - set(seen)):
            coverage.add(variant, point, pr, fmt_t(t), "MISSING-CORNER", missing_detail)
    return out
