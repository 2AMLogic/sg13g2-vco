# `margin-decks/` — the row-6 startup-margin ladders as fleet deck-list units (issue #50)

The local bench's margin deck, run on the batch fleet. `gen_decks.py` renders
`testbench/tb_vco_core_margin.spice.tmpl` per corner with its tokens
substituted exactly as `osc_bench.sh`'s `osc_render` substitutes them (same
ladder, same 6 ns transient, same oscillation criterion), so the fleet runs the
bench's own deck and `grade_margin_fleet.sh` grades the returned traces with
the same `osc_metrics` and the same bracket (`osc_margin_grade_traces`, the
grading half of `osc_margin_corner`). Nothing in the margin method is
re-stated here.

- **Corners**, read from the two committed declarations, never restated: the
  33 `run_pvt_sweep.sh` declares (its `MARGIN_*` lists — the nominal corner as
  the reference, plus MOS {ss,ff,sf,fs} × CAP {bcs,wcs} × HBT {bcs,wcs} ×
  T {−40,125} °C) and the 8 DR-004 corners `supply_stage2.sh` enumerates for
  the margin pass (rails × {SLOW,FAST} × T {−40,125} °C). `manifest.tsv` is
  the list.
- **Decks**: `../../netlist-snapshots/<record-id>/mg_<corner>.spice`, with
  their `model-inputs/` beside them. Three things differ from a local render,
  each because the deck leaves the host: model paths are `$PDK_ROOT/…`; at
  125 °C the varactor instances are on `svar_loc` (the ruled `rd` variant,
  `model-inputs/svar_rd125.spice`), and at −40 and 27 °C they stay on the
  PDK's `sg13_hv_svaricap`; and every deck carries the ngspice-46 operating
  point as a `.nodeset` — the fleet's ngspice-47 cannot start this deck
  without it (`../pvt-grid-hot125-rd/README.md` "The engine").
- **Stage 3** (`gen_decks.py --stage3`, issue #595): the other 58 ladders,
  every temperature on `model-inputs/svar_overlay.spice`, the sanctioned
  `vj = 0.3357` overlay ([`../supply-stage3/README.md`](../supply-stage3/README.md),
  issue #628). Its `manifest.tsv` reads `overlay` in the `varactor` column.
  Nothing here changes for stage 1 and stage 2.
- **Logs**: `../../corners/<record-id>/mg_<corner>.log`, the engine's raw
  output per ladder (`collect_logs.py`). None of the 41 shows a homotopy or
  NaN line: each `op` converges directly.
- **Grades**: `../../records/<id>-margin{,-summary}.csv` (stage 1, the layout
  of `run_pvt_sweep.sh`'s margin CSVs) and `…-stage2-margin{,-summary}.csv`
  (with `vsup_v`, the layout of `run_supply_stage2.sh`'s).

```bash
sim/oscillator-core/klt-sim/margin-decks/gen_decks.py \
    --decks sim/oscillator-core/netlist-snapshots/<id> --requests . --record-id <id>
# one job per request: --submit-only refuses the engine pin on a deck request in klt 0.9.2
# (it still launches; the job id is on stderr), so collect with --attach
uvx --from "klayout-tools==0.9.2" klt sim request-margin-1.request.json --backend batch --attach <job>
# (how the stage-1 ladders ran. At the 0.10.10 pin a deck request's --dry-run and --submit-only
#  defer the pin instead, issue #635; the active ladder commands are in ../supply-stage3/README.md)
sim/oscillator-core/grade_margin_fleet.sh evidence/margin manifest.tsv stage1 OUT_MARGIN.csv OUT_SUMMARY.csv
```

| Request | Job | Ladders |
|---|---|---|
| `request-margin-1…9.request.json` | `klt-sim-11e09360f27c`, `…-e1ace4182dc8`, `…-0e965404dc6e`, `…-6001233fc697`, `…-dc7ca55cb2ee`, `…-1caaaf0977f5`, `…-3422e375ec31`, `…-97c4fcbef6d9`, `…-c0e806f7674a` | 41 (5 per request, the last 1) |
| `evidence/probe/` — four one-deck probes that sized the run | `klt-sim-5d7aa84e85e5`, `…-004b48c5ad4d`, `…-90ab35a0c2b9`, `…-c11dff65725e` | 4 |

Each ladder took 88–100 s on the fleet (c7i.4xlarge / m7i.4xlarge spot); every
one returned all 27 traces. `evidence/margin/attach-N.json` is the collected
report of job N; each unit directory keeps `unit.json` (the deck and output
digests) and the deck the runner expanded. The traces themselves are in the
fleet artifact store (`margin-ladder-traces.tar.gz` in
`manifests/artifacts/oscillator-core-20261206-pvt-grid-closeout.manifest.json`).
`../pvt-grid-hot125-rd/verify_all.sh` re-hashes every committed deck against
its unit's `deck_sha256`.
