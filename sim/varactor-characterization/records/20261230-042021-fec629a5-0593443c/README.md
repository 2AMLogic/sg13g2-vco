# Record 20261230-042021-fec629a5-0593443c -- the DR-006 substrate-varactor device bench (issue #664)

- **Claim under test.** DR-006 "Decision (amended)" item 3: probes P1-P5 with `mos_small` as the control,
  well-tied and substrate-connected, at TT / +27 C, each read against the directed `r_eff` >= 1.427 at 5 GHz.
- **This record grades NO `spec/target-spec.md` row.** Row 2 stays binding, #198 stays parked, and no cell is
  admitted to the ten clearing corners by anything here.
- **Result: 26 of 26 fleet units measured. P1, P2, P3 and P5 meet the device threshold; `small` and P4 miss.**
  2,184 cell points and 364 of 364 reference points pass (worst 0.0002 % of |Y|); `missing.csv` has no rows.

At 5 GHz, substrate-connected, oscillator Vctrl 3.3 V / 0 V:

| Cell | C_sub 3.3 V / 0 V (fF) | r_eff | against 1.427 | Q 3.3 V / 0 V | G 3.3 V / 0 V (uS) |
|---|---|---:|---|---|---|
| small (control) | 18.812 / 13.929 | 1.3506 | misses | 22.05 / 20.33 | 26.8 / 21.5 |
| p1 | 30.105 / 20.376 | 1.4775 | meets | 18.07 / 22.69 | 52.3 / 28.2 |
| p2 | 41.210 / 26.789 | 1.5383 | meets | 11.46 / 18.25 | 113.0 / 46.1 |
| p3 | 51.838 / 33.125 | 1.5649 | meets | 7.39 / 13.29 | 220.5 / 78.3 |
| p4 | 26.771 / 18.855 | 1.4198 | misses | 16.75 / 15.29 | 50.2 / 38.7 |
| p5 | 27.414 / 18.486 | 1.4830 | meets | 19.15 / 21.17 | 45.0 / 27.4 |

P1-P3 keep the control's `w` and `l` and raise multiplicity `Nx` to 2, 3 and 4; P5 lengthens the channel `l`.
The loss comes with it: P3 has the largest ratio and
the lowest Q (7.39 at 3.3 V). P4 misses by 0.0072. `r_eff` alone satisfies none of DR-006's admission conditions
(bank, fixed C, loaded Q, centre, ten corners).

**Junction.** J(Vctrl) = C_sub(Vctrl) - C_tied(source = 3.3 - Vctrl) is flat over all 13 biases, varying by less than 0.0003 fF peak to peak:
small 8.360, p1 9.247, p2 10.126, p3 11.004, p4 11.217, p5 8.678 fF (`junction.csv`). Across all biases and cells,
J differs from the card's series-R figure at 3.3 V reverse bias (`card_j_eff_5ghz_ff`) by at most 0.00022 fF.

**Controls.** The well-tied `small` reproduces `20260909-231619-de50891` to within 0.00043 % in C and 0.0011 % in Q at all nine
shared biases and four frequencies, although that record used a different `mosvar.osdi` and ngspice-46. The
substrate-connected `small` is within 0.011 % of DR-006's card figures (18.81 / 13.93 fF, 1.3506)
(`control-comparison.csv`).

## What ran

`run_bench.sh submit` with `DR006_CAPACITY_WAIT_S=1800`, then `run_bench.sh collect`, from checkout `fec629a5` on
`loom-crew-12`, pinned klt 0.10.10, three requests in one `klt sim --batch-set`, all on the batch fleet. No local
SPICE ran for this record, so it has no `local-probe/`.

| Request | Job | Units | Instance |
|---|---|---:|---|
| `substrate-a` | `klt-sim-384ffc7fcd0d` | 7 of 7 pass | c7i.4xlarge spot |
| `substrate-b` | `klt-sim-b4dfa4db51e3` | 6 of 6 pass | c6i.4xlarge spot |
| `tied` | `klt-sim-622aae8f5e77` | 13 of 13 pass | c6i.4xlarge spot |

**An earlier attempt the same day launched nothing** (`fleet/attempt-1/`, 03:47Z, 600 s wait): jobs
`klt-sim-d1776523d836`, `klt-sim-5ee2d5c7a9ef`, `klt-sim-363ccf56a1d9` were accepted and stayed `pending`. The log
shows the provisioner unable to prepare its vCPU reservation; the host's root disk was found full a few minutes
later, which is the likely cause but is not proven. All three were cancelled while queued
(`fleet/attempt-1/cancel.log`, account number redacted) before the resubmission. The four jobs left pending by
record `20261225-234750-861910e1-393a32c8` were read back as `cancelled`.

The substrate-connected units each report a `nonconvergence` warning: the DC solve falls through gmin stepping and
is recovered by source stepping. They pass, in about 0.3 s each on the fleet runner.

## Provenance

- **Engine:** ngspice-47 on the runner, binary sha256 `8b94cdad49b3cf0e3ff5ce20421ac44e9051e6aa4f1756d1d6144542ac3aaa3c`
  (differs from the submitting host's build, as the reports record). klt 0.10.10 client, 0.10.9 runner.
- **PDK:** IHP-Open-PDK 0.3.0 (runner stamp `store:0.3.0`, matching). `cornerMOShv.lib` (section `mos_tt`) sha256
  `5a1f862dc304fdfe2fb9758b15d54809a688d83c3ce981dad2e8473b3e93481a`.
- **OSDI:** the PDK's `mosvar.osdi`, sha256 `25e64a374ab523dbfeb7ffed75dcb8b086ee10f06120a9074bd68b92d7b0fb41`.
- **Model:** deck-local `decks/svar_overlay.spice` (`ab583df5...00ee`), the PDK subcircuit with only `dsubw`'s `vj`
  changed to 0.3357 (`sim/README.md` "Model overlay policy"). Not a surrogate.
- **Inputs:** `decks/` (three requests, two bodies, overlay); their digests are in `report-integrity.csv`.
- **Raw evidence:** unit directories in the fleet artifact store,
  `manifests/artifacts/varactor-characterization-20261230-042021-fec629a5-0593443c.manifest.json`.

## Method and limits

The method is `klt-sim/dr006-device-bench/README.md`'s: 1 A AC into each cell, Y = 1 / Z, C = B / (2 pi f),
Q = |B| / G, checked against an ideal series-RL-plus-C network in every unit. One corner (TT, 27 C), one run per
bias, no repeat variance. No bank, fixed C, loaded Q or centre is evaluated. A simulation of the corrected diode
card cannot show that the physical well diode matches it.

Tables: `summary.md`, `endpoints.csv`, `junction.csv`, `admittance.csv`, `known-answer.csv`,
`control-comparison.csv`, `report-integrity.csv`, `missing.csv`.
