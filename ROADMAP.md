# Roadmap

sg13g2-vco is an LC voltage-controlled oscillator on IHP SG13G2, built with
klayout-tools and the open xschem + ngspice flow, whose job is to produce
recorded evidence for each row of its ratified target spec and to surface the
tool gaps met on the way. The deliverable it drives toward is all 11 T1 items
of [`signoff/t1-report.json`](signoff/t1-report.json) graded `met`, with
phase noise (spec row 4) measured by a documented open-tool method.

Status as of 2026-12-21, `main` @ `bbed39fe`. This file orders the work and
grades nothing. The verdict of record is
[`signoff/t1-report.json`](signoff/t1-report.json); per-row results are in
[`signoff/characterization.md`](signoff/characterization.md), and the
reasoning behind each uncited item is in [`signoff/README.md`](signoff/README.md).

## Where it stands

The graded report (klt 0.10.10, 11-item checklist vendored in
[`signoff/design-evidence-tiers.md`](signoff/design-evidence-tiers.md)) reads
**5 of 11 T1 items met**, the same count as on 2026-11-13. Items 6 and 8
have measured failures. Item 11 has clean ERC, but the LVS tool refused
the comparison before it ran. Verifying power delivery still requires a
passing LVS comparison with the supplies paired.

| Item | State | Evidence or owner |
|---|---|---|
| 1 Design sources | met | `design/vco.sch`, `design/vco.spice`; inventories |
| 2 Layout | met | `layout/vco.gds`, reproducible via `layout/generate.sh` |
| 3 DRC clean | met | IHP-native DRC report; coverage limits in `layout/PROVENANCE.md` |
| 4 LVS clean | unmet, `no_evidence` | #62, #162 |
| 5 Corner verification vs the ratified spec | unmet, `no_evidence` | rows 1/2/3/6/7/8 graded (#50, closed); #53 (row 4), #362 (row 5), #363 (row 9), #595 (supply cross) |
| 6 Monte Carlo evidence | unmet, `check_failed` | sixteen `klt yield` envelopes cited (#244, closed); rows 1 and 2 fail; DR-007 still proposed |
| 7 Post-layout verification | unmet, `no_evidence` | #260 |
| 8 Characterization report | unmet, `check_failed` | 1 pass, 5 fail, 3 pending, 3 condition |
| 9 Testbenches shipped | met | `sim/` benches with known-answer method checks |
| 10 Repo hygiene | met | `check-all.sh` gates, CI |
| 11 Power delivery (structural) | unmet, `check_errored` | `layout/erc/vco-erc.json` exists (#330, closed); #37 waits on item 4 |

What the unmet items have behind them:

- **Spec.** All 12 rows of `spec/target-spec.md` are ratified as targets
  (DR-003, DR-004). DR-005 and DR-006 are ratified. DR-007 (statistical row
  classification), DR-008 (clock output interface statement) and DR-009
  (stage-3 supply cross) are `proposed`.
- **Corner grid, done (#50).** The graded grid covers all 135 PVT points
  (`sim/oscillator-core/records/20261206-204103-682295e6-pvt-grid-closeout.md`).
  Row 8 passes (worst 1.0156 mW against 10 mW). Rows 1, 2 and 3 fail at
  135/135 points: band centre 4.1193 GHz against a 4.5 GHz floor, tuning
  ratio 1.0956 against 1.15, mean Kvco 212.4 MHz/V against 381. Row 6 fails
  (1.83 against 3.0 at its binding 125 °C corner). Row 7 swing is met at the
  nominal rail and fails at 2.970 V / 125 °C (0.3683 V against 0.40 V); its
  BVCEO compliance is not graded.
- **Supply cross.** DR-004's stage 2 ran in the same record: 98 comparisons,
  17 `ESCALATION_REQUIRED`. That fired DR-004's own falsifier, and DR-009
  requires the full 405-point cross (#568, closed). The first submit and the
  2026-12-11 retry returned zero reports
  (`sim/oscillator-core/klt-sim/supply-stage3/retry-20261211/README.md`).
- **Varactor shortfall.** DR-006 was ratified 2026-11-26 and amended: the
  candidate screen found no qualifying bank among the four recorded
  geometries, a shortfall returns to design work, and row 2 stays binding.
- **Phase noise (row 4).** The ISF estimator is known-answer checked, and the
  grid generator, per-corner reducer (#329, closed) and completeness grader
  are committed (`sim/phase-noise/README.md`). The 135 nominal-rail corners
  and the 18 stage-2 supply sub-corners still need measurements.
- **LVS.** IHP's runset pairs 43/43 devices, 10/10 nets and 9/9 pins after
  the reviewed label-order step (#80). Its strict top-port check still logs
  three port-name findings (#162). The curated extraction recognised 4 of 42
  devices at klt 0.9.2 and recognises 6 at 0.10.10, including both inductors.
  `klt lvs` still refuses the reference. The sanctioned route is the
  `klayout-runset` engine, whose grading the runset allowlist unblocks (since 0.9.2, #416).

## Now

No open issue is ready for dispatch: all 14 carry `loom:blocked`. These are
the `loom:important` ones, in the order their gates could clear.

1. **Run DR-009 stage 3, the 405-point supply cross** (#595). Requests, the
   row-6 deck generator and the full-cross grader are merged. Since #628 the
   four tuning requests and the 58 stage-3 ladders carry the sanctioned
   `vj = 0.3357` overlay at all three temperatures
   ([graded-run model policy](sim/README.md#model-overlay-policy-svaricap-dsubw-issue-95)),
   so the submit goes into a fresh output directory: the 2026-12-10 shard maps
   were made for other decks. The overlay does not move the bench at -40 and
   27 °C, and at 125 °C reads 36-53 MHz higher in frequency and 12-23 mV
   higher in swing than the card stage 1 and stage 2 ran, so the escalation
   report reads its 125 °C comparisons of rows 1 and 7 twice
   ([probe](sim/oscillator-core/klt-sim/supply-stage3/overlay-shift-probe/README.md)).
   Completion requires an append-only record grading rows 1, 6, 7 and 8
   under the `supply_stage2.sh` rule.
2. **Measure row-4 phase noise at nominal and off-nominal rails** (#53).
   Stage 1 is 810 units across 135 nominal-rail corners, and #53 asks the
   operator for two decisions before any of them is submitted. The first is
   waveform storage (about 240 GB with the current save policy). The second
   is the 45 corners at 125 °C. All 450 units at 125 °C in the
   oscillator-core grid the plan reads aborted with `timestep_too_small`, so
   `run_pn_sweep.sh --generate` gives all 45 a 27 °C fallback carrier. A
   one-corner probe (record `20261224-130806-8d002729`, #629) now shows the
   deck returning a valid result at 125 °C under the #571 overlay on a local
   engine, with both stock cards aborting every unit; no fleet run of it
   exists. The operator either has the deck fixed first or
   accepts a grid that stays `INCOMPLETE`
   ([bench notes](sim/phase-noise/README.md#update-issue-53-the-graded-grid-machinery-and-what-it-found)).
   Then record the `grade_pn_grid.py` verdict at 1 MHz and 10 MHz for the
   complete nominal grid. Stage 2 separately requires an append-only row-4
   record covering all 18 supply sub-corners from
   [the phase-noise driver](sim/phase-noise/run_supply_stage2.sh).
   Use the #571 overlay for both stages.
3. **LVS closure** (#62, #162). Needs a clean strict top-port result with no
   name exception, plus a native `klt lvs` report with power-connectivity
   evidence. Done when: item 4 cites a `match` report produced against the
   allowlisted runset revision.

## Next

- **Loaded-tank Q bench, row 5** (#362) and **supply-pushing bench, row 9**
  (#363). Both are parked on #198. Done when: each row has a graded record
  and `signoff/characterization.md` shows a verdict for it.
- **Post-layout verification** (#260, item 7). Its #50 blocker has cleared;
  it still waits on #53 and #62. Done when: a `klt pex` report with its
  `body_bias` status is cited, or the exact refusal is recorded as the blocker.
- **Power delivery** (#37, item 11). The `klt erc` half is committed
  (`erc_status: clean`). Done when: item 4's LVS report carries the supply
  pairing and item 11 grades.
- **Review the DRC/LVS refresh tracker** (#266). The records were refreshed
  under klt 0.8.0 in #316 and the pin is now 0.10.10. Check its acceptance
  criteria against `main` and close or narrow it accordingly.

## Later

- **A design response to the row 1/2/3 misses.** DR-006 routes the shortfall
  to design work. Question first: does a bounded device bench (DR-006
  Decision 3) find a bank that clears the admission gates, so #198 can run
  against a replacement inventory?
- **Rows 6 and 7 at the hot and low-rail corners.** Question first: does
  stage 3 (#595) confirm the misses elsewhere in the cross? DR-009 says any
  response waits for that.
- **Row 4 margin.** The pre-#79 pilot corner read −102.28 dBc/Hz at 1 MHz
  against −105. Question first: what does the graded grid say, and how much
  of the gap is inside the non-PDK inductor model's error bar?
- **Monte Carlo, item 6.** Rows 1 and 2 fail on the merits; rows 4, 5 and 9
  are declared gaps that wait on #53, #362 and #363; an unratified DR-007
  keeps the item unmet regardless.

## Blocked and waiting

- **Stage-3 submission (#595)** needs a batch submit worker (#601). Its
  tuning and ladder requests satisfy the graded-run model policy since #628.
- **Stage-1 phase-noise run (#53)** awaits two operator decisions: the
  nominal grid's waveform save policy, and how to handle the 45 corners at
  125 °C that may leave the grid `INCOMPLETE`. Approving storage alone does
  not release the 810 units. The 18-point stage-2 supply record is also
  outstanding.
- **Decision, #198:** DR-006 Decision 2 retired the four-geometry, 270-corner
  inventory; the operator sets any replacement. Gates #198, #362, #363.
- **Ratification:** DR-007, DR-008, DR-009. DR-009 and the #571 model-overlay
  note record that they were auto-selected and can be overturned.
- **LVS, #62 and #162:** the ruling of 2026-10-19 requires an identity-pinned
  verification showing a clean strict-port result. Two upstream report drafts
  are committed, A
  ([`inductor-terminal-order.md`](layout/upstream-reports/inductor-terminal-order.md))
  and B ([`inductor-port-names.md`](layout/upstream-reports/inductor-port-names.md));
  the operator decides whether to file each. The klt-side investigation,
  2AMLogic/klayout-tools#6903, has closed. The layout tracker #59 stays open
  through its final phase, LVS closure and signoff refresh in #62. #37 also
  waits on #62.
- **PDK on dispatch hosts, #266:** `layout/drc.sh`, `layout/lvs.sh` and
  `klt netlist design/vco.sch --check` need the IHP PDK and KLayout 0.30.12.

## Not planned

- A PLL around this oscillator (`spec/target-spec.md` scopes it out).
- Accepting, suppressing or hiding the three strict top-port findings (ruled
  out on #62).
- Editing a ratified bound to match a measurement; a contradicting result is
  a superseding decision record (DR-003's rule). Row 2 stays binding at 1.15
  (DR-006 Decision 1).
- `tnom = T` as a production model workaround (`sim/README.md`).
- A hand-launched local grid in place of the stage-3 batch run (#595).

## Open direction questions

1. Rows 1, 2 and 3 fail at all 135 PVT points and DR-006's screen found no qualifying varactor bank. Will the operator commission the bounded device bench of DR-006 Decision 3 (and with which designs), or is a different design route or a superseding record for rows 1 and 2 the next step?
2. Stage 1 of row-4 phase noise (#53) needs two decisions before the 810 nominal-rail units are submitted. Should they retain about 240 GB of waveforms or use a reduced save policy? And for the 45 corners at 125 °C, which may leave the grid `INCOMPLETE`, should the deck be fixed first or does the operator accept an incomplete grid? Stage 2 still needs its own record for 18 supply sub-corners.
3. Does the operator ratify DR-007, DR-008 and DR-009? The stage-3 requests carry the sanctioned overlay since #628, with the #571 policy unchanged. Before the escalation report is read, should the 18 stage-2 vertices and the nominal-rail 125 °C reference also be measured on it, so that the 405-point grid sits on one card and the 125 °C comparison is like for like?
4. For LVS (#62, #162): are upstream reports A and B to be filed, and what authorises the identity-pinned verification run that the 2026-10-19 ruling requires?
5. Row 7's BVCEO compliance and row 6's sub-rung resolution are named as not discharged by stage 3 and have no owning issue. Should each get one, or are they deferred?
