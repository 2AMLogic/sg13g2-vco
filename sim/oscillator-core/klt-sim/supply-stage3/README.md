# `supply-stage3/` — DR-009 stage 3: the supply cross on the fleet (issue #595)

DR-009 requires the full MOS × MIM × HBT × T grid crossed with the three rails (405 model-grid points). The 3.300 V third
is stage 1 (graded, unchanged). Of the other 270 model-grid points, the 18 stage-2 aggregate vertices already ran
(`../supply-stage2-post79/`) and are not re-run. This directory expresses the remaining **252 model-grid points × the
10-point `Vctrl` axis = 2520 units** as four requests. `gen.sh` writes them: it regenerates stage 2 first and copies its
four rail-edited bodies and two model includes byte for byte under the same names, so stage 2 and stage 3 share one body
per rail and one estimator, and the body edits are written only in stage 2's generator.

```bash
sim/oscillator-core/klt-sim/supply-stage3/gen.sh
uvx --from "klayout-tools==0.9.2" klt sim --batch-set \
    request-stage3-rail2p970-tneg40p27.json request-stage3-rail2p970-hot125-rd.json \
    request-stage3-rail3p630-tneg40p27.json request-stage3-rail3p630-hot125-rd.json \
    --wait-for-capacity 600 --max-units-per-job 55 -o evidence --format json
```

## Status: submitted 2026-12-10, **0 of 2520 units measured**

The submit made **48 shards**: 46 launched and failed, and **2 never launched** (`klt-sim-7984b23f98cf`, request
`request-stage3-rail2p970-hot125-rd`; `klt-sim-a88a58943798`, request `request-stage3-rail3p630-tneg40p27`). Both stayed
`state: "submitted"` with no receipt after `batch_no_capacity` refusals (`evidence/submit.stderr:66`), so their 105 units
were never attempted; the other 46 shards carry 2415 units. The 46 launched shards took 4-1011 s from launch to failure
(median ~270 s; 12 of 46 inside 90 s, 22 over 300 s). Their receipts record only `state: "failed"`, no error code. The
cause was read directly by re-attaching three of them (one per request family except the 125 C, 2.970 V one:
`klt sim <request> --backend batch --attach <job>`), which returned

```
engine_version_unmet: request requires ngspice 47; the batch runner's report reported no ngspice version
```

For the other 43 launched shards the same cause is inferred, not observed (none of the seven shards of the unsampled
family was attached). The `engine_version: "47"` pin (required: the fleet's ngspice-47 cannot start this deck without the
ngspice-46 operating-point hint, see `../pvt-grid-hot125-rd/README.md`) fails closed when the runner reports no engine.
The batch-set summary calls the launched shards `not_launched` and exited 4 with `refused: 4` for all four requests. Filed as
[klayout-tools#9649](https://github.com/2AMLogic/klayout-tools/issues/9649). Nothing was run locally and the pin was not
relaxed. `evidence/` holds the submit log, the batch-set summary and the 46 failed receipts (job ids are in
them). The 2 unlaunched shards have no receipt; they appear only in `batch-shards.json`.

Still owed once the runner reports its engine: re-submit, and launch the two unlaunched shards named above, which a plain
re-submit does not pick up: `klt sim --batch-set … --resume` with the same outdir `evidence`
(the tool's own instruction), the stage-3 margin ladders (row 6, the 33 + 8 corners' stage-3 analogue), `grade_fleet_grid.py`, and the stage-3 escalation/grade report.
