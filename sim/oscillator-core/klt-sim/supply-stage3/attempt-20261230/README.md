# `attempt-20261230/` — stage-3 submit and partial collection (issue #595)

**Result: 367 of 2520 new units measured. Stage 3 is not complete and nothing is graded.** No row verdict follows
from this record. No target bound changed, and no simulator ran on the submitting host.

- Host `loom-crew-10`, 2026-12-30 02:03-04:30 UTC, client klt `0.10.10` (the repository pin), fleet ngspice `47`.
- All four requests dry-ran `valid`, `warnings: []`, runner `match`, ngspice `47` before the first submit.
- Commands: `klt sim ... --backend batch --resume --wait-for-capacity 600 --max-units-per-job 55` into
  `../evidence-overlay/`, first as one `--batch-set` with `--max-concurrent-jobs 7`, then one request at a time with
  `--max-concurrent-jobs 4`. Reports here come from a final `--attach <map> --collect-partial` (launches nothing).

## What is measured

The 367 units are distinct (rail, process, temperature, `Vctrl`). They cover 30 complete 10-point curves and 16
partial ones, out of the 252 new curves. The 18 stage-2 vertices are not part of this count.

| Directory | Units passing / in request | Jobs collected |
|---|---|---|
| `request-stage3-rail2p970-tneg40p27/` | 106 / 840 | `klt-sim-745b104bcb90`, `klt-sim-b2349047d12c` |
| `reattach-klt-sim-963ba1275cb5/` | 53 (same request) | `klt-sim-963ba1275cb5` |
| `request-stage3-rail2p970-hot125/` | 52 / 420 | `klt-sim-118200ea2269` |
| `request-stage3-rail3p630-tneg40p27/` | 104 / 840 | `klt-sim-7b5a2eb41fc6`, `klt-sim-4a23cb6f4484` |
| `request-stage3-rail3p630-hot125/` | 52 / 420 | `klt-sim-a3f336573ad5` |

`passing` is the klt unit status (the unit ran and its measurements were extracted), not a spec grade. In each
`report.json.gz` the other units read `error` / `lost_shard`. No separate batch receipt files were written; job
identity and the runner environment are in each report's `environment.remote.fleet[]`.

**`klt-sim-963ba1275cb5` is not in the live 2970 mV cold map.** It finished on 2026-12-29, its download failed here on a
full disk, and `--resume` then replaced its entry. Its report was recovered with
`--attach klt-sim-963ba1275cb5` against `handoff-batch-shards.json` (the December 29 map). Merge it as a fifth
report; do not rerun those 53 units.

## The 58 row-6 ladders: 0 measured

`gen_decks.py --stage3` rendered all 58 decks (12 requests), and `check_decks.py` passed them. No ladder job
reported `done`. Launches failed on fleet admission (`cannot read the launch reservations`, `cannot read a launch
ceiling`), and the run also hit the full disk.

## Why it stopped

- The root filesystem of `loom-crew-10` repeatedly reached 0 bytes free. This session's own files were under 200 MB.
  It broke one download, one report write and shell output capture.
- The fleet refused launches with `batch_no_capacity` after 600 s waits, and one launch call timed out after 900 s.
- `job-status.txt` is the last `--job-status` read of every job ID seen: 7 `done`, 38 `pending` (accepted, no
  instance booted), and 32 with no answer (refused or never uploaded). The pending jobs were not cancelled.

## To continue

`batch-shards.json` in each directory is the live map at collection time. From `supply-stage3/`, restore each to
`<out>/<request>/batch-shards.json` and run the `--resume` command above with a new or the same `<out>`; then
`--attach <map> --collect-partial` reads whatever has finished. A new `<out>` does not carry the measured units'
checkpoints, and whether `--resume` there re-reads already-collected shards is untested. Keep the reports here
as the durable copy and pass them to `merge_fleet_units.py` (decompressed) for any job that has expired.
