# Record 20261225-234750-861910e1-393a32c8 -- the DR-006 substrate-varactor device bench (issue #637)

- **Claim under test.** DR-006 "Decision (amended)" item 3 permits a bounded device bench before any campaign
  admission: probes P1-P5 with `mos_small` as the control, well-tied and substrate-connected, admittance against
  frequency and bias at TT / +27 C, both bias endpoints included. Each cell is then read against DR-006's device
  threshold, the directed `r_eff` >= 1.427 at 5 GHz.
- **This record grades NO `spec/target-spec.md` row.** Row 2 stays binding. #198 stays parked: no cell is admitted
  to the ten clearing corners by anything here.
- **Result: 0 of 26 fleet units measured. Every cell is `open` against the threshold, which is neither a pass nor
  a fail.** The batch fleet accepted the jobs and launched none of them. The admittance, C, J, loss and `r_eff` of
  every cell at every bias are missing. `missing.csv` lists all 364 expected points per cell and 364 reference points.
- **What was measured: two units, on this host's engine.** A pre-flight probe of one unit per connection at one
  bias (1.65 V) ran with `klt sim --backend local` before the submit. It shows the bench works on the real
  varactor model and that its measured J agrees with the model at this bias. Only fleet data enters a threshold verdict.

## What ran

| Step | What happened |
|---|---|
| `run_bench.sh probe` | Two one-unit requests (`substrate-a`, `tied`), source 1.65 V, `--backend local`, one after another: both `pass`. The substrate-connected unit took 141.6 s, the well-tied unit 0.4 s. |
| `run_bench.sh submit` (23:26:50Z) | The bench's two-request form as one `klt sim --batch-set --wait-for-capacity 600`, pinned klt 0.9.2. Jobs `klt-sim-e2a840dfb438` (substrate-connected) and `klt-sim-65bd34c3a9f3` (well-tied): accepted, `submitted`, and still `pending` at 600 s, so `not_launched` (exit 4). |
| `run_bench.sh submit` (22:47:56Z, earlier form) | Jobs `klt-sim-9249cea0bdad` and `klt-sim-abdcd3d40546`: the same outcome. |
| `run_bench.sh collect` | This directory. No report and no unit directory came back from the fleet, so `reports/` is empty and nothing went to the artifact store. |

`fleet/` holds the second submit's `batch-set.json`, `set-manifest.json`, `submit.status` and `submit.stderr`.

**The four jobs were still `pending` when this record was collected (23:47Z) and were not cancelled: this host
has no profile that can.** Each holds a launch reservation on the fleet's shared budget. They should be
cancelled or read back by job ID with the corresponding original inputs.

The requests in `decks/` come from commit `22f4e450`, made eight seconds before the 23:26:50Z submission.
Their filenames, two 13-unit sweeps and 900 s timeouts agree with the manifest and submit log. Each request
resolves its relative netlist and overlay inside the archive. No fleet report was returned to attest their hashes.

The subsequent three-request bench at `861910e1` split the substrate-connected axis at 1.65 V and set the
substrate and tied corner timeouts to 480 s and 120 s respectively. This put each job within the 3600 s
whole-job ceiling. That revision was never submitted.

The first submit (22:47Z) carried the bench before two findings of this session: a 12-point bias axis without
1.65 V, and a 120 s corner timeout, which the substrate-connected operating point does not fit (below).

## Method

`klt-sim/dr006-device-bench/gen_requests.py` is the whole bench's text; `reduce_bench.py` forms every number in
this directory from the reports and the decks, and nothing else.

- **Cells** (DR-006 "Recorded geometries" and rows 14-18, `Ny` = 1): `small` (control) 3.74 / 0.30 um, Nx 1;
  `p1` 3.74 / 0.30, 2; `p2` 3.74 / 0.30, 3; `p3` 3.74 / 0.30, 4; `p4` 6.00 / 0.30, 1; `p5` 3.74 / 0.55, 1.
- **Model.** The OSDI `mosvar` core through the PDK's `sg13_hv_svaricap` subcircuit, carried in the deck as
  `svar_loc` (`decks/svar_overlay.spice`: stage 3's file, byte for byte) on the sanctioned `dsubw` card,
  `vj = 0.3357` (`sim/README.md` "Model overlay policy"). No deck names `sg13_hv_svaricap`; stage 3's
  `check_decks.py` refuses one that does. Not a surrogate.
- **Connections.** Substrate-connected is the oscillator's wiring: both gates on the source, the well on the hot
  node at 3.3 V DC, bn on the substrate; oscillator Vctrl = the source value. Well-tied is the committed
  testbench's wiring: the gates at the hot node (0 V DC), W and bn on the source; oscillator Vctrl = 3.3 - the
  source value.
- **Admittance.** A 1 A AC source into each cell's hot node, so Z = v(h_<cell>). Two `.meas` scalars per point
  return Re Z and Im Z; then Y = 1 / Z, G = Re Y, B = Im Y, C = B / (2 pi f), Q = |B| / G, the impedance
  method of `sim/varactor-characterization`.
- **Axes.** Bias: 0, 0.3, 0.6, 0.9, 1.2, 1.5, 1.65, 1.8, 2.1, 2.4, 2.7, 3.0, 3.3 V, both connections, 13 units
  each. The committed nine-point set plus four points that make it symmetric about 1.65 V, so
  J(Vctrl) = C_sub(Vctrl) - C_tied(source = 3.3 - Vctrl) pairs the connections by device state at every bias.
  Frequency: 14 points from 0.5 to 20 GHz on a 0.1 GHz linear AC grid. TT (`mos_tt`), 27 C.
- **Verdict.** `r_eff` = C_sub(Vctrl = 3.3 V) / C_sub(Vctrl = 0 V) at 5 GHz, the directed ratio; `meets` at
  >= 1.427 (the screen's `R_CLEAR`), `misses` below, `open` when a datum is missing.
- **Known answer.** The ideal series-RL network shunted by C (`sim/testbench-common/ref-network.inc`) is
  measured in every unit at the same 14 frequencies and compared with its closed-form Y to 0.1 % of |Y|.

## The local pre-flight probe (`local-probe/`)

Where SPICE ran: **this dispatch host's ngspice-47, not the batch fleet.** klt 0.9.2 (the repo pin),
`--backend local`. One unit per connection at source 1.65 V, the band centre and the one source value at which
a unit per connection pairs by device state (3.3 - 1.65 = 1.65).

At 5 GHz, TT, 27 C, Vctrl 1.65 V:

| Cell | C_sub (fF) | Q_sub | C_tied (fF) | Q_tied | J = C_sub - C_tied (fF) | Card J, series R, 5 GHz (fF) |
|---|---:|---:|---:|---:|---:|---:|
| small | 14.0945 | 20.45 | 5.7347 | 82.42 | 8.3598 | 8.3598 |
| p1 | 20.7069 | 22.60 | 11.4602 | 35.66 | 9.2468 | 9.2468 |
| p2 | 27.2821 | 17.96 | 17.1556 | 19.08 | 10.1265 | 10.1265 |
| p3 | 33.7748 | 12.97 | 22.7708 | 11.73 | 11.0040 | 11.0040 |
| p4 | 19.1240 | 15.41 | 7.9071 | 64.08 | 11.2170 | 11.2169 |
| p5 | 18.7895 | 21.20 | 10.1119 | 46.27 | 8.6776 | 8.6776 |

Source: `local-probe/junction.csv`. The last column is the card's own figure for a series rsubw-J branch at
3.3 V reverse bias, computed from the deck's instance lines and the overlaid card's text; it is a card
calculation, and DR-006's J column (8.41 / 9.29 / 10.16 / 11.04 / 11.33 / 8.73 fF, without the series
resistance) is the same calculation.

- **J is the card's junction.** Measured J agrees with the card's series-R figure within 0.0001 fF in all six cells,
  at the one bias measured. So the subtraction pairs the core correctly, the core reads the same from its gate
  side and its well side, and the well-to-substrate junction sits at 3.3 V reverse bias as the DR-006 screen
  assumes. That is one bias: the endpoints, where `r_eff` is read, were not measured.
- **The loss the junction adds.** With bn on the substrate the small cell's Q at 5 GHz falls from 82 to 20;
  p3, the widest of the narrow-well probes, reads 13. These are the cells as the oscillator wires them.
- **Known answer: 28 of 28 reference points within 0.1 % of |Y|; worst 0.0002 %** (`local-probe/known-answer.csv`).
- **Against the committed well-tied record.** The control's well-tied C at source 1.65 V, 5.7347 fF, lies
  between the committed record's 1.2 V and 1.8 V points (6.2043 and 5.6303 fF), with its Q (82.42) between
  theirs (76.07 and 83.98). The committed nine biases were not run, so `control-comparison.csv` is empty; the
  comparison it will make is with `records/20260909-231619-de50891.csv`, same source voltages and frequencies.
  That record was made with a self-built `mosvar.osdi` (sha256 `83b1a26e...`) on ngspice-46; this bench loads the
  PDK's prebuilt binary on ngspice-47, so a difference there has two candidate causes.

**The operating point.** The substrate-connected deck's DC solve does not converge by direct Newton iteration on
ngspice-47: every run fell through dynamic and true gmin stepping to source stepping, which completed. That took
140 to 211 s per unit on this host. With only the
`dsubw` card removed from a scratch copy the same deck solved in about a second, so the reverse-biased junction
is what makes it hard. Giving every corner its exact operating point as `.nodeset` cards was tried and did not
help. No solver option is set and the deck is not altered; the corner timeout is 480 s, and that is why the
substrate-connected axis is two requests. An earlier probe, with a 120 s corner timeout, had one such unit
killed. klt reports the gmin-stepping warnings as a `nonconvergence` warning diagnostic on the unit; the unit
passes.

## Provenance

- **Collection checkout** `861910e1`. The archived fleet inputs below are from the submission checkout `22f4e450`.
- **PDK:** IHP-Open-PDK v0.3.0 (`sim/pdk.json`), `PDK_ROOT` = `/home/ubuntu/share/pdk`. Loaded by the decks,
  by content digest: `cornerMOShv.lib` (section `mos_tt`) `5a1f862dc304fdfe2fb9758b15d54809a688d83c3ce981dad2e8473b3e93481a`;
  `sg13g2_svaricaphv_mod.lib`, the stock v0.3.0 bytes that it includes, `1462f67e80da7f5fa6f6b51efb0eb0e4dc7ef2da28d8bfde95a19ce2a780580a`.
- **Overlay:** `decks/svar_overlay.spice` `ab583df5ab1c52f12738057d27f9429cd797086b121fd659af3e1a996df900ee`,
  the PDK subcircuit with only `dsubw`'s `vj` changed from 0.1 to 0.3357 (IHP-Open-PDK PR #1102, merge commit
  `0243d867c6b7493526b141d2e4d74afa027e5b8e`, applied by `sim/tools/svaricap_overlay.py`). It is identical to
  `sim/oscillator-core/klt-sim/supply-stage3/svar_overlay.spice`. `$PDK_ROOT` is never written.
- **Archived input digests (SHA-256)**
  - `body-substrate.spice` `7660931815c454dda77fccded7b58f1957f437a0226bfc03d73f1cd269984773`
  - `body-tied.spice` `57d8a86d7abb54898ea923e0ef05e1c952473d1d78755c4c36ad66445b9497fd`
  - `request-substrate.json` `9bb5032dc9ffa0661856891df8cebdbd5a39a6de8a7d0ddac640702517517450`
  - `request-tied.json` `9efbf9d9c41ae361a539714ed74ca3e561f0f41b608b0c04b63e6245865d2304`
- **OSDI binary:** `libs.tech/ngspice/osdi/mosvar.osdi`, the binary loaded on the probe host, sha256
  `25e64a374ab523dbfeb7ffed75dcb8b086ee10f06120a9074bd68b92d7b0fb41`, as the two probe reports record it
  (`local-probe/provenance.csv`). The fleet requests name the same file under `$PDK_ROOT` on the runner; none ran.
- **klt 0.9.2** (`.github/klt-version`), commit `046ba74652fc096bd97071fc3237f7159dd40183`.
- **ngspice-47**, this host's binary, sha256 `39ca1adb826660324c3626f72bd946ec40704f0f3fc8e243c623f76e24b3eee2`,
  the build the stage-2 fleet reports record. No compatibility mode was selected: the requests set no
  `ngspice_init`, like every other OSDI request in this repo.

## Files

| Path | Contents |
|---|---|
| `decks/` | the two 23:26Z requests with their decks and overlay |
| `reports/` | empty: the fleet returned nothing |
| `fleet/` | the 23:26Z submit: batch-set summary, set manifest (job ids), status and stderr |
| `missing.csv` | each missing cell or reference point with request, connection, source bias, oscillator bias, frequency and reason |
| `endpoints.csv`, `junction.csv`, `admittance.csv`, `known-answer.csv`, `control-comparison.csv` | the fleet tables: headers and `open` rows only |
| `report-integrity.csv` | no report for each request |
| `local-probe/` | measured probe tables, summary and provenance |
| `summary.md` | the tables as `reduce_bench.py` prints them |

The raw probe reports, resolved corner decks and ngspice logs were staged outside Git. During review,
`sim/store-evidence.sh` reported that `KLT_ARTIFACT_BROKER` was unset. Upload of `local-probe.out.tar.gz`
(SHA-256 `e778b7ed71010bcd47f20bc95fcdf6033c9ae3a2a297dd78a7005329ffc327ec`) and its manifest
remain pending. The six original files are recoverable from this PR's reviewed commit `3c40d662` under
this record's `local-probe/` directory.

## What this does not show

- **No `r_eff`, no C, J or loss at either endpoint, for any cell.** Whether any of P1-P5 meets 1.427 is not
  known. The probe's one bias cannot say: the junction's contribution to the ratio is set at the endpoints.
- **Nothing from the batch fleet's engine.** The probe is one engine build at one bias, run once per connection;
  no repeat variance was measured.
- **The control against its committed record** at the nine biases, and against DR-006's card figures for the
  substrate-connected small cell (18.81 / 13.93 fF, 1.3506): not run.
- **No bank, no fixed C, no loaded Q, no centre.** DR-006's admission conditions need all of those across ten
  corners; this bench is the device step before them.
- **The physical well diode.** The overlay is the upstream fix to a model card; whether the corrected card is
  right is not something a simulation of that card can show.

## To finish it

```bash
sim/varactor-characterization/klt-sim/dr006-device-bench/run_bench.sh
```

One command: generate, submit to the fleet (pinned klt, `--wait-for-capacity 600`), collect into a new record
like this one. If the fleet again accepts a job without launching it, `run_bench.sh attach WORKDIR` waits on it
by job id and submits nothing. The four pending jobs above should be cancelled first.
