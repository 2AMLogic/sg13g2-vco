#!/usr/bin/env python3
"""Tie the committed klt sim requests of this run to what the fleet actually ran (stdlib only; no klt).

  verify_receipts.py receipts MAX_UNITS_PER_JOB REQ.json MEMBER_DIR [REQ.json MEMBER_DIR ...]
      A receipt's `request_sha256` is klt's canonical digest of the request AS SUBMITTED: the request
      document with the CLI-folded `batch.max_units_per_job`, minus the submission-only
      `batch.capacity_wait_s` / `batch.max_concurrent_jobs` (klayout_tools.sim_batch_shards.
      request_sha256, compact sorted JSON). MEMBER_DIR holds the run's batch-receipt*.json (one per
      shard of a split run) and its report.json, whose environment names the netlist digest. Every
      receipt is recomputed from the committed request and netlist. MAX_UNITS_PER_JOB is "none" when
      the request was submitted without the flag.

  verify_receipts.py decks REQ.json REPORT.json [REQ.json REPORT.json ...]
      A deck-list request names no netlist; each report unit carries the sha256 of the deck it ran.
      Every deck file the request names is re-hashed and compared with its unit's `deck_sha256`.

Prints one line per receipt / unit and exits 1 on any mismatch.
"""
import glob, hashlib, json, os, sys


def sha_file(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def canonical_request_sha256(req, max_units_per_job):
    if max_units_per_job != "none":
        req = dict(req)
        req["batch"] = dict(req.get("batch") or {}, max_units_per_job=int(max_units_per_job))
    batch = {k: v for k, v in (req.get("batch") or {}).items() if k not in ("capacity_wait_s", "max_concurrent_jobs")}
    if batch:
        req = dict(req, batch=batch)
    else:
        req = {k: v for k, v in req.items() if k != "batch"}
    return hashlib.sha256(json.dumps(req, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def receipts(argv):
    muj, pairs, bad = argv[0], list(zip(argv[1::2], argv[2::2])), 0
    for req_path, where in pairs:
        req = json.load(open(req_path))
        report_path = os.path.join(where, "report.json")
        report = json.load(open(report_path)) if os.path.exists(report_path) else {}
        # klt 0.9.2 receipts carry no netlist digest; the report's environment does (both clients).
        got_net = sha_file(os.path.join(os.path.dirname(req_path), req["netlist"]))
        found = sorted(glob.glob(os.path.join(where, "batch-receipt*.json"))
                       + glob.glob(os.path.join(where, "*", "batch-receipt*.json")))
        if not found:
            print("MISMATCH %-40s no batch-receipt*.json" % os.path.basename(where.rstrip("/")))
            bad += 1
            continue
        for rp in found:
            rec = json.load(open(rp))
            got_req = canonical_request_sha256(req, muj)
            want_net = rec.get("netlist_sha256") or (report.get("environment") or {}).get("netlist_sha256")
            ok = got_req == rec.get("request_sha256") and got_net == want_net
            bad += not ok
            print("%s %-40s job %s  state %-7s request %s  netlist %s" % (
                "OK      " if ok else "MISMATCH", os.path.basename(where.rstrip("/")), rec.get("job_id"),
                rec.get("state"), "match" if got_req == rec.get("request_sha256") else "DIFF",
                "match" if got_net == want_net else "DIFF"))
    return 1 if bad else 0


def decks(argv):
    pairs, bad = list(zip(argv[0::2], argv[1::2])), 0
    for req_path, rep_path in pairs:
        req, rep = json.load(open(req_path)), json.load(open(rep_path))
        env = rep.get("environment") or {}
        rem = env.get("remote") or {}
        jobs = rem.get("fleet") or ([rem] if rem.get("job_id") else [])
        print("%s %s  jobs %s  engine %s  runner %s" % (os.path.basename(req_path), rep.get("status"),
              ",".join("%s(%s)" % (j.get("job_id"), j.get("state")) for j in jobs), env.get("engine_version"),
              ",".join(sorted({str(j.get("runner_klt_version")) for j in jobs}))))
        by_id = {d["id"]: d for d in req["decks"]}
        for u in rep["units"]:
            deck = os.path.join(os.path.dirname(req_path), by_id[u["id"]]["deck"])
            ok = sha_file(deck) == u.get("deck_sha256") and u.get("status") == "pass" and not u.get("missing_outputs")
            bad += not ok
            print("   %s %-34s %s  outputs %d  %.0f s" % ("OK      " if ok else "MISMATCH", u["id"], u.get("status"),
                                                         len(u.get("outputs") or []), u.get("duration_s") or 0))
    return 1 if bad else 0


def main(argv):
    rest = argv[2:]
    if argv[1] == "receipts":
        if len(rest) < 3 or len(rest) % 2 != 1:
            sys.exit(__doc__)
        return receipts(rest)
    if argv[1] == "decks":
        if not rest or len(rest) % 2:
            sys.exit(__doc__)
        return decks(rest)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
