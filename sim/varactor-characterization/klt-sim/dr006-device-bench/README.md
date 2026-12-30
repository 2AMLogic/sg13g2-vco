# `dr006-device-bench/` -- the DR-006 substrate-varactor device bench (issue #637)

A device-level bench of the substrate-connected varactor, the bounded step DR-006 permits before any campaign
admission ("Decision (amended)" item 3): probes P1-P5 with `mos_small` as the control, well-tied and
substrate-connected, admittance against frequency and bias at TT / +27 C, both bias endpoints included. Each
cell is then read against DR-006's device threshold, the directed `r_eff` >= 1.427 at 5 GHz. It replaces nothing
in the retired 270-corner campaign (#198) and grades no `spec/target-spec.md` row.

**Status: measured.** Record `sim/varactor-characterization/records/20261230-042021-fec629a5-0593443c/` holds all 26 fleet units: P1, P2, P3 and
P5 meet the 1.427 device threshold at 5 GHz (`r_eff` 1.4775, 1.5383, 1.5649, 1.4830); `small` (1.3506) and P4
(1.4198) miss. The earlier record `20261225-234750-861910e1-393a32c8` holds 0 of 26, with its local pre-flight probe.

## Cells

DR-006 "Recorded geometries" (small) and "Other design candidates" rows 14-18; `gen_requests.py` reads both
tables out of `sim/tank-screen/dr006_screen.py` and refuses to differ from them.

| Key | w (um) | l (um) | Nx | Ny |
|---|---:|---:|---:|---:|
| `small` (the control, `mos_small` of the committed record) | 3.74 | 0.30 | 1 | 1 |
| `p1` | 3.74 | 0.30 | 2 | 1 |
| `p2` | 3.74 | 0.30 | 3 | 1 |
| `p3` | 3.74 | 0.30 | 4 | 1 |
| `p4` | 6.00 | 0.30 | 1 | 1 |
| `p5` | 3.74 | 0.55 | 1 | 1 |

## Connections

| Connection | Deck | Gates | Well `W` | `bn` | Oscillator `Vctrl` |
|---|---|---|---|---|---|
| substrate-connected | `body-substrate.spice` | the source `vct` | the hot node, 3.3 V DC | 0 | the source value |
| well-tied | `body-tied.spice` | the hot node, 0 V DC | the source `vct` | same node as `W` | 3.3 - the source value |

The substrate-connected deck is the oscillator's own wiring (`design/vco.spice`); the well-tied deck is the
committed testbench's (`tb_mos_varactor_vscan.spice.tmpl`). Both instantiate `svar_loc`, the deck-local
`svar_overlay.spice`.

## Model

`svar_overlay.spice` is `sim/oscillator-core/klt-sim/supply-stage3/svar_overlay.spice` byte for byte: the PDK's
`sg13_hv_svaricap` subcircuit with only `dsubw`'s `vj` changed from 0.1 to 0.3357, the sanctioned overlay
(`sim/README.md` "Model overlay policy"). The OSDI `mosvar` core is the PDK's own; nothing stands in for it.
`gen_requests.py` runs stage 3's `check_decks.py` on both decks after every write, so a deck on the stock card,
or one that names `sg13_hv_svaricap`, is refused.

## Axes

- **Bias:** 0, 0.3, 0.6, 0.9, 1.2, 1.5, 1.65, 1.8, 2.1, 2.4, 2.7, 3.0, 3.3 V on both connections, 13 units each.
  The committed well-tied record's nine points plus four that make the set symmetric about 1.65 V, so that
  J(Vctrl) = C_sub(Vctrl) - C_tied(source = 3.3 - Vctrl) pairs the connections by device state at every bias
  (DR-006 "What the junction does to the ratio"; #483), never at equal source voltage.
- **Frequency:** 14 points, 0.5 to 20 GHz, each on the 0.1 GHz linear AC grid the request sweeps.
- **Corner:** `mos_tt` (TT), 27 C, as commissioned. No other corner is run, and none is implied.

## Method

A 1 A AC source drives each cell's hot node, so Z = v(h_<cell>). Two `.meas` scalars per point return Re Z and
Im Z (a netlist `.meas` returns a node voltage's `vr`/`vi` and nothing else), and `reduce_bench.py` forms
Y = 1 / Z, G = Re Y, B = Im Y, C = B / (2 pi f), Q = |B| / G: the impedance method of
`sim/varactor-characterization`.

- **J and its loss.** J(Vctrl) = C_sub(Vctrl) - C_tied(3.3 - Vctrl) at 5 GHz; G_J is the same difference of G.
  The card's own figure, J in series with `rsubw` at 3.3 V reverse bias, is computed beside it from the deck's
  instance lines and the overlaid card's text, as a comparison and not as a measurement.
- **Verdict.** `r_eff` = C_sub(Vctrl = 3.3 V) / C_sub(Vctrl = 0 V) at 5 GHz, the directed ratio, not max over
  min. `meets` at >= 1.427 (the screen's `R_CLEAR`), `misses` below, `open` when a datum is missing: missing
  data is neither a pass nor a fail. A cell that meets it is reported with its loss at both endpoints, because
  `r_eff` alone does not satisfy DR-006's admission conditions.
- **Known answer.** The ideal series-RL network shunted by C, the four cards of
  `sim/testbench-common/ref-network.inc`, is measured in every unit at the same frequencies and checked against
  its closed-form Y to 0.1 % of |Y|.
- **Control.** The well-tied `small` against the committed record `20260909-231619-de50891` at the same nine
  biases and four frequencies, and the substrate-connected `small` at 5 GHz against DR-006's card figures for
  it (18.81 / 13.93 fF, 1.3506). References, not pass limits.

## Files

| File | What it is |
|---|---|
| `gen_requests.py` | the whole bench's text: cells, wiring, axes, measurements; writes the six generated files below, and `--check` refuses a drifted one. No SPICE. |
| `svar_overlay.spice`, `body-substrate.spice`, `body-tied.spice` | generated: the overlaid varactor and the two decks |
| `request-substrate-a.json`, `request-substrate-b.json`, `request-tied.json` | generated: the three `klt sim` requests |
| `run_bench.sh` | the cold start: generate, submit to the fleet, collect into a record |
| `reduce_bench.py` | the reports of a record to CSV tables and `summary.md`; exit 1 on missing or invalid evidence |

## Running it

```bash
sim/varactor-characterization/klt-sim/dr006-device-bench/run_bench.sh
```

No arguments: it regenerates and checks the decks, submits the three requests to the Spot batch fleet in one
`klt sim --batch-set` (the pinned klt in `.github/klt-version`, `--wait-for-capacity 600`), and collects what
comes back under `sim/varactor-characterization/records/<record id>/`, append-only, with the raw unit
directories in the fleet artifact store. Every unit runs on the fleet; no ngspice is launched on the dispatch
host. The collector reads member directories from klt’s set manifest and archives the submit-time snapshot. Each missing
cell or reference point is listed in `missing.csv` with connection, bias and frequency. Fleet measurements require
a batch report whose job ID matches the request in the set manifest. Grading checks the deck and overlay hashes
even when klt omits their paths, the TT/+27 °C corner, and the reference at each frequency and bias.
When a reference fails, the affected observations stay visible as `open` in `admittance.csv` and `junction.csv`.
The script exits 1 for a partial fleet record.
If the run has raw outputs, collection uses `sim/store-evidence.sh` with `KLT_ARTIFACT_BROKER`.
A failed upload leaves the archive and tables in the work directory. Collection can be retried there.

| Step | Use |
|---|---|
| `run_bench.sh generate` | rewrite and check the decks and requests |
| `run_bench.sh check` | `klt sim --dry-run` on each request: composes the units, runs nothing |
| `run_bench.sh probe WORKDIR` | two one-unit debug requests on this host’s engine at source 1.65 V. Failures return klt’s exit status and leave diagnostics in the work directory. Collection can publish fleet results when probe reports are missing or unreadable. |
| `run_bench.sh submit WORKDIR` | snapshot inputs in `WORKDIR/inputs` and submit from there. Each submission needs a fresh `WORKDIR/run`. |
| `run_bench.sh attach WORKDIR` | a job the fleet accepted but did not launch stays queued; this waits on it by job id and submits nothing |
| `run_bench.sh collect WORKDIR` | `WORKDIR/run` and `WORKDIR/probe` to a new record |

For a work directory from before submit-time snapshots, restore the original request files, both
`body-*.spice` decks and `svar_overlay.spice` into `WORKDIR/inputs/` before attaching or collecting.
The 23:26Z submission’s files are archived together under its record’s `decks/` directory.

`check` and `probe` need `PDK_ROOT` (`source sim/env.sh`).

## Two things the bench had to get right

**The substrate-connected operating point is slow.** Its DC solve does not converge by direct Newton iteration
on ngspice-47: it falls through gmin stepping to source stepping, which completes in two to four minutes per
unit. Removing only the `dsubw` card from a scratch copy makes it a one-second solve, so the reverse-biased
junction is the cause. An exact `.nodeset` hint did not help. Nothing is changed for it: no solver option, the
deck as designed, and a 480 s corner timeout.

**Each job fits the fleet's whole-job ceiling.** klt bounds a batch job by timeout x units + 120 s and the fleet
kills a job at 3600 s. Thirteen units at 480 s would exceed that, so the substrate-connected bias axis is two
requests; the well-tied request, at 120 s a corner, stays whole. `gen_requests.py` checks every request's bound.

## The record, and what it does not show

`records/20261230-042021-fec629a5-0593443c/README.md` is the narrative and has the endpoint table: capacitance, ratio, Q and G. It is one
corner and a device screen only; no bank, fixed C, loaded Q or centre is evaluated, and whether the corrected
diode card matches silicon is not something it can show.

If the fleet accepts a job but does not launch it within the wait, a longer `DR006_CAPACITY_WAIT_S` helps a slow
launch, and `klt sim --cancel <job id>` withdraws a queued job before a resubmission.
