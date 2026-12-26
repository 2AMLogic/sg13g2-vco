# `pvt-grid-hot125-rd/` — the 125 °C row of the graded PVT grid, and what it took to run it (issue #50)

Three directories hold the fleet submissions that closed #50; this one is the
stage-1 grid and holds the probes, the generator of the initial guess every
later request reuses, and the verifier for the whole run.

| Directory | What ran | Units |
|---|---|---|
| `pvt-grid-hot125-rd/` (this) | the 125 °C row of the row-10/11 grid on the ruled `rd` varactor (450), the band-centre units at −40/27 °C that carry the supply current row 8 is graded from (90), and the probes | 540 + 32 |
| `../margin-decks/` | the row-6 startup-margin ladders: 33 stage-1 corners + the 8 DR-004 stage-2 corners, as deck-list units | 41 |
| `../supply-stage2-post79/` | the DR-004 stage-2 supply sub-corners: {2.970, 3.630} V × {SLOW, TYP, FAST} × 3 temperatures | 180 |

Record: `../../records/20261206-204103-682295e6-pvt-grid-closeout.md`.

## Why the row had not run, and the two things that were needed

**1. The `dsubw` card (operator ruling, 2026-12-06).** The pinned PDK gives the
varactor well diode `vj = 0.1` with no `tnom`, so it follows the global 27 °C
reference and returns a NaN junction capacitance at 125 °C
(`records/20261110-050317-2287682-hot-startup-leakage-trace.md`). The operator
ruled option `a`: re-reference that one card to the run temperature (the `rd`
variant of `../hot-startup-trace/`), as a documented bench decision with a
stated bound. `vco_core_body_rd125.spice` is the stage-1 body with its 32
varactor instances on `svar_loc`; `svar_rd125.spice` is the #303 file
byte-for-byte. Nothing else in the deck changes.

**Stated bound of that decision**, from what is measured:

- *Convergence.* Unreferenced, the card aborts every 125 °C unit (0/450 on
  2026-11-05; and today's control `c0` at 125 °C, job `klt-sim-326281a87d13`,
  still aborts at `xq1`'s first timepoint with the initial guess below in
  place). Referenced, 450/450 start.
- *Operating point.* The two references differ by 5 × 10⁻⁵ relative in total
  supply current at 125 °C (the leakage record's `op` probes: 16 nA against
  0.1 nA of well leakage over the 32 instances, on a 0.21 mA tail).
- *What the reference moves.* Only the bottom-wall junction potential, and by
  hand arithmetic from the card and the instance geometry (`cjo` × `area` =
  1.2 × 10⁻²⁶ F per instance) the capacitance it multiplies is nothing; the
  tank's well capacitance is the sidewall term (`cjp`, `php`, `mjsw`), which
  `vj` does not enter. The 27-referenced card has **no** finite value at
  125 °C to be an approximation of, so this is the PDK's card evaluated at its
  own reference, not an estimate of something else.
- *Not bounded by anything here.* The physical well diode at 125 °C; and the
  `vj = 0.1` defect itself (upstream fixed it to 0.3357), which the fleet
  image carries at **every** temperature, so it is a property of this whole
  record and of the retained −40/27 °C rows, not of the hot row alone.
- **Policy.** `sim/README.md` "Model overlay policy" names the `vj = 0.3357`
  overlay as the sanctioned route. The ruling chose `rd` for this issue; the
  [“Historical exception” note](../../../README.md#model-overlay-policy-svaricap-dsubw-issue-95)
  records that choice as a historical one-off with the bound above, and
  requires the overlay for all future graded runs.

**2. The engine (a Builder decision, validated below, not ruled).** The batch
image has run ngspice-47 since 2026-11-13 (AMI `ami-09c14f55df4958cbd`). On it
this deck's transient operating point does not converge from the default
start: the direct Newton attempt fails and every homotopy fallback hands
VBIC's self-heating limiter a NaN (`The temperature limiting function received
NaN`, then `Transient op failed, timestep too small`). It does so at both
temperatures tried without a workaround (27 and 125 °C; −40 °C was not run
without one) — the same regression `../yield/records/20261115-190000-*`
worked around with `selft=0` at 27 °C only. Probe 1 reproduced it on the fleet
for the plain body at 27 °C (`klt-sim-35dbaa646216`) and for the `rd` body at
125 °C (`klt-sim-3bf66af18bd3`). Filed as [klayout-tools#9182](https://github.com/2AMLogic/klayout-tools/issues/9182).

A `.nodeset` carrying the retained ngspice-46 operating point
(`gen_nodeset.py`, read from the one full ngspice-46 "Initial Transient
Solution" the repo holds) lets the same deck converge to the same solution
with self-heating **on**. It is a pure initial guess: no netlist byte, model,
device parameter, analysis or measurement changes, and every hinted request
pins `engine_version: "47"`, the engine the hint was validated on, so an
image change fails closed instead of mixing engines inside one record.

Measured bound of the hint (`compare_retained_46.py`, output of
`verify_all.sh`), against retained ngspice-46 values of the same decks:

| Comparison | Worst relative difference |
|---|---|
| 12 units at TYP / SLOW / FAST, −40/27 °C. All seven measurements at Vctrl = 3.3 V (six units), ten-period time at Vctrl = 0 V (six units). 48 comparisons total | 3.8 × 10⁻⁶ (`t_10_periods` identical at all 12) |
| the #303 control decks, 2 ns: `rd` at 27 °C 0.585848 V vs 0.5858467; `rd` at 125 °C 0.5051639 vs 0.5051826; `c0` at 27 °C 0.5844151 vs 0.5844139 | 3.7 × 10⁻⁵ (the documented local-vs-fleet platform gap; local ngspice-46 gave 0.5051628) |
| the 90 band-centre units against the 5 ns grid's ten-period time | 4.2 × 10⁻⁶ |
| negative control: `c0` at 125 °C with the hint | still aborts — the hint does not cure `dsubw` |

For scale, the yield record's `selft=0` deviation moves the 27 °C swing by
−4.2 × 10⁻³. Locally (`evidence/local-ngspice47p1-probes/`, five single-unit
debug runs on this worker's 47p1, scratch `HOME`, no compatibility mode) the
20 ns six-measurement set at tt / 0 V / 27 °C with the hint equals the retained
ngspice-46 values on five measurements to all printed digits and on the supply
current to 3 × 10⁻⁶ relative; without the hint the same deck aborts
(`log-V0-plain27.txt`, and `log-V2c-rd125-plain.txt` for the `rd` body at
125 °C).

The hint is applied as klt `options.nodeset` for corner requests and as a
`.nodeset` card before `.control` in the rendered margin decks.

## Two tool facts a re-run will meet

- **Client/runner skew.** The runner is klt 0.9.0 and the published image
  pointer carries no images, so nothing pre-launch can say so; this host's
  klt 0.10.1 is refused with exit 87 after the instance launches
  (`evidence/probe-attempt1-client-0.10.1/`, jobs `klt-sim-d78c7b4b99ef`,
  `klt-sim-46ad77456ab6`; the open tracker for it is [klayout-tools#9114](https://github.com/2AMLogic/klayout-tools/issues/9114)).
  Every submission here used the repo pin through a
  throwaway environment, as the host rules direct:
  `uvx --from "klayout-tools==0.9.2" klt sim … --wait-for-capacity 600`.
  0.9.2 has no `--portable-paths`.
- **`--submit-only` and `engine_version` do not compose in 0.9.2** for deck
  requests: the pin is checked against a payload that carries no engine
  version, so the client exits 1 *after launching* the job
  (`../margin-decks/evidence/margin/submit-N.stderr`). The job ids are in
  those logs and each job was collected with `--attach`. A blocking submit
  or a `--dry-run` with the pin on a deck request fails the same way. Filed
  as [klayout-tools#9181](https://github.com/2AMLogic/klayout-tools/issues/9181).
- **Neither fact holds at the `0.10.10` pin (2026-12-26, issue #635).** A 0.10 client reads the
  published image pointer before any upload (`published_runner` in a `--dry-run` report: runner klt
  0.10.0, ngspice 47, when the read succeeds), so a skew is refused on the worker instead of after
  launch; and a deck-list request's `--dry-run` carries the `engine_version` pin as deferred under
  `warnings[]` instead of failing (measured on a generated stage-3 ladder request at `0.10.10`; the
  same dry run at `0.9.2` fails `engine_version_unmet`; `--submit-only` is documented to defer the
  pin the same way and was not run). The commands under "Reproducing" are how
  this grid ran and stay at `0.9.2`; the active stage-3 commands are in
  [`../supply-stage3/README.md`](../supply-stage3/README.md).

## Reproducing

```bash
sim/oscillator-core/klt-sim/pvt-grid-hot125-rd/gen.sh        # inputs + requests (byte-checked)
sim/oscillator-core/klt-sim/pvt-grid-hot125-rd/verify_all.sh # committed evidence vs what ran
uvx --from "klayout-tools==0.9.2" klt sim --batch-set \
    request-hot125-rd.json request-row8-bandcentre-nonhot.json \
    --wait-for-capacity 600 --max-units-per-job 55 -o out --format json
```

`gen.sh` derives the PDK body from today's `design/vco.spice` and requires it
byte-identical to `../remeasure-nonhot-post79/vco_core_body.spice`
(sha256 `9ce081a6…`), the body the graded −40/27 °C rows were measured on.
`gen_requests.py` writes every request from that re-measure's request with
only the differences named in its docstring, so the 125 °C row is measured by
the same estimator and analysis as the rows it completes. The `*.as-submitted.json`
files are probe-2's first attempt (the full hint naming `vcm`, a node the #303
bodies lack: a klt `netlist` error with the measurement still produced, kept
under `evidence/probe2-nodeset/`).

## What is committed, and what is stored

In git: the requests and inputs, batch receipts, submit logs, reports, the
probes' units, and a declared sample of per-unit `corner.cir` + `ngspice.log`:
`tt_typ_typ_1p650V_125C`, `ss_wcs_wcs_3p300V_125C`, `ff_bcs_bcs_0p000V_125C`
(hot row); `tt_typ_typ_1p650V_27C`, `ff_bcs_bcs_1p650V_n40C` (band centre).

Complete per-unit outputs are in the fleet artifact store
(`manifests/artifacts/oscillator-core-20261206-pvt-grid-closeout.manifest.json`):
`pvt-grid-hot125-rd-units.tar.gz` (450 units), `row8-bandcentre-units.tar.gz`
(90), `stage2-units.tar.gz` + `stage2-single-job-units.tar.gz` (180),
`margin-ladder-traces.tar.gz` (41 × 27 traces).

| Evidence | Jobs |
|---|---|
| `probe/` — probe 1, no hint: plain 27 °C and `rd` 125 °C, both abort | `klt-sim-35dbaa646216`, `klt-sim-3bf66af18bd3` |
| `probe2-nodeset/` — probe 2: the 2 ns controls (first attempt) and 18 ten-nanosecond units across TYP / SLOW / FAST | `klt-sim-7b4095d8ad4c`, `klt-sim-a92335eb5cbe`, `klt-sim-2e38b6b8c895`, `klt-sim-469bb01c85fc` |
| `grid/request-hot125-rd/` | `klt-sim-dbef33e42d8e`, `…-d08fea075b22`, `…-2cba4d5d4120`, `…-ba71a1af9ea2`, `…-3b688c0cdbd2`, `…-b33f90c1a053`, `…-36b50c0657be`, `…-cfb0a68ea212`, `…-6a7baef06194` |
| `grid/request-row8-bandcentre-nonhot/` | `klt-sim-99a44ed8abd1`, `klt-sim-f31e5e274f1e` |
| `grid/request-probe2b-ns-*-2ns/` — the controls, clean `pass` | `klt-sim-78317908ccac` (`rd`), `klt-sim-326281a87d13` (`c0`: 27 °C pass, 125 °C the negative control) |

Every unit of the corner path carries klt's `nonconvergence` diagnostic (the
homotopy notes: dynamic and true gmin stepping fail, source stepping
completes); 47 units at −40 °C also carry `singular_matrix: check node
xcvp1.bi2`. Both are warnings on a path that ends in a measurement equal to
the validated engine's. The margin decks, which run an `op` before each
transient, show neither.
