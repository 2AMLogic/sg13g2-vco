# `supply-stage2-post79/` — the DR-004 stage-2 supply sub-corners on the fleet (issue #50)

DR-004 stage 2: `{2.970, 3.630} V × {SLOW, TYP, FAST} × {−40, 27, 125} °C`, the
process vertices aggregate, each over the stage-1 10-point `Vctrl` axis — 180
units in four `klt sim` requests. `gen.sh` (via `gen_requests.py`) writes each
request from the committed stage-1 re-measure request with only these
differences:

- **Body per (rail, varactor)**: the stage-1 body with exactly the two edits
  `run_supply_stage2.sh`'s `osc_render` makes for a non-nominal rail — the one
  `VSUP VDD 0 dc` line rewritten to the sub-corner rail and the startup `.ic`
  centred on it with the same 10 mV perturbation. At 125 °C the same body on
  the ruled `rd` varactor, exactly as the stage-1 hot-row body differs from the
  stage-1 PDK body. Each body is checked by undoing the edits and requiring the
  stage-1 PDK body byte for byte.
- **`options.nodeset`** (the ngspice-46 operating point) and
  `engine_version: "47"` — see `../pvt-grid-hot125-rd/README.md` "The engine".

```bash
sim/oscillator-core/klt-sim/supply-stage2-post79/gen.sh
uvx --from "klayout-tools==0.9.2" klt sim --batch-set \
    request-stage2-rail2p970-tneg40p27.json request-stage2-rail2p970-hot125-rd.json \
    request-stage2-rail3p630-tneg40p27.json request-stage2-rail3p630-hot125-rd.json \
    --wait-for-capacity 600 --max-units-per-job 55 -o evidence --format json
```

| Request | Body | Units | Jobs |
|---|---|---|---|
| `request-stage2-rail2p970-tneg40p27.json` | `vco_core_body_rail2p970.spice` | 60 | `klt-sim-be5396a0f3ee`, `klt-sim-02bfc9becb93` |
| `request-stage2-rail2p970-hot125-rd.json` | `vco_core_body_rail2p970_rd125.spice` | 30 | `klt-sim-fa35e0df6b12` |
| `request-stage2-rail3p630-tneg40p27.json` | `vco_core_body_rail3p630.spice` | 60 | `klt-sim-ce188b29658e`, `klt-sim-0499e9347a60` |
| `request-stage2-rail3p630-hot125-rd.json` | `vco_core_body_rail3p630_rd125.spice` | 30 | `klt-sim-6daf21c8ccf6` |

180/180 pass. The per-unit evidence kept in git is a declared sample —
`tt_typ_typ_3p300V_125C` at 2.970 V (the row-7 swing miss),
`ff_bcs_bcs_0p000V_n40C` at 2.970 V (the closest row-2 ratio of the record,
1.14948), `tt_typ_typ_1p650V_27C` at 3.630 V and `ff_bcs_bcs_1p650V_125C` at
3.630 V (the highest core power) — plus reports and receipts; the complete
outputs are in the fleet artifact store (`stage2-units.tar.gz`,
`stage2-single-job-units.tar.gz`).

**Grades** (`../../records/<id>-stage2-units.csv`, `…-stage2-graded.csv`, by
`grade_fleet_grid.py`, which takes the rail from the `vsup_v` column so a
sub-corner rail is never merged with the nominal one) and the DR-004
escalation report (`…-supply-stage2.csv`, `report_supply_stage2_fleet.sh`:
`s2_status` from `supply_stage2.sh`, the one implementation of the rule,
applied to the fleet CSVs). The stage-2 margin ladders are in
`../margin-decks/`.
