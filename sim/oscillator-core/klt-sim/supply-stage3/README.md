# `supply-stage3/` — DR-009 stage 3: the supply cross on the fleet (issue #595)

DR-009 requires the full MOS × MIM × HBT × T grid crossed with the three rails (405 model-grid points). The 3.300 V third
is stage 1 (graded, unchanged). Of the other 270 model-grid points, the 18 stage-2 aggregate vertices already ran
(`../supply-stage2-post79/`) and are not re-run. This directory expresses the remaining **252 model-grid points × the
10-point `Vctrl` axis = 2520 units** as four requests. `gen.sh` writes them; the rail-edited bodies are byte-identical to
stage 2's (checked in `gen_requests.py`), so stage 2 and stage 3 share one body per rail and one estimator.

```bash
sim/oscillator-core/klt-sim/supply-stage3/gen.sh
uvx --from "klayout-tools==0.9.2" klt sim --batch-set \
    request-stage3-rail2p970-tneg40p27.json request-stage3-rail2p970-hot125-rd.json \
    request-stage3-rail3p630-tneg40p27.json request-stage3-rail3p630-hot125-rd.json \
    --wait-for-capacity 600 --max-units-per-job 55 -o evidence --format json
```

## Status: submitted 2026-12-10, **0 of 2520 units measured**

All 46 shards were accepted, launched and failed within ~90 s. Re-attaching any of them
(`klt sim <request> --backend batch --attach <job>`) returns

```
engine_version_unmet: request requires ngspice 47; the batch runner's report reported no ngspice version
```

so the `engine_version: "47"` pin (required: the fleet's ngspice-47 cannot start this deck without the ngspice-46
operating-point hint, see `../pvt-grid-hot125-rd/README.md`) fails closed on every unit. The batch-set summary calls the
same shards `not_launched`. Filed as
[klayout-tools#9649](https://github.com/2AMLogic/klayout-tools/issues/9649). Nothing was run locally and the pin was not
relaxed. `evidence/` holds the submit log, the batch-set summary and the 46 failed receipts (job ids are in them).

Still owed once the runner reports its engine: re-submit (or `--resume` with the same outdir), the stage-3 margin ladders
(row 6, the 33 + 8 corners' stage-3 analogue), `grade_fleet_grid.py`, and the stage-3 escalation/grade report.
