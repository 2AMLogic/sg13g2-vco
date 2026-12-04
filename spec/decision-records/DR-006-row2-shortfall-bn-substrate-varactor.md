# DR-006: Row-1/row-2 shortfall for the bn=substrate varactor -- bounded option (b) first, row-2 supersession (a) as the stated fallback

- **Status**: **ratified** 2026-11-26 -- option (b) at the stricter
  threshold `r_eff >= 1.427` (F/V = 0.227); see Decision 1. **No row of
  `spec/target-spec.md` is edited by it.** The option (a) supersession text
  below stays proposed text only, and the row-2 X and Y need their own
  operator ruling if (b) finds no cell.
- **Date**: 2026-10-10 (ratified 2026-11-26)
- **Decided by**: Builder agent, issue #184 (recommendation); ratified by the
  operator (rjwalters) in attended `/fleet:decide` r20 on #198, which set the
  threshold
- **Supersedes**: none. It resolves the handoff `design/README.md`,
  "Re-tune against the corrected netlist (#93)" ("Decision needed (separate
  decision record; not made here)") left by the
  #93 re-tune, and builds on DR-005 (which created the shortfall) and
  DR-003 §Decision 2 (whose achievability arithmetic it re-derives).

## Context

DR-005 tied each varactor's `bn` to the p-substrate, as the layout must have
it. That put the PDK's `dsubw`/`rsubw` well-to-substrate junction on the tank
(`sim/bn-substrate-tank/README.md`). The #93 re-tune then searched for a
sizing that recovers rows 1 and 2 and found none
(`design/README.md`, "Re-tune against the corrected netlist (#93)";
`sim/bn-substrate-tank/records/20261009-2100-2eb3659-candidate-screen/`):

- 0 of 374 screened candidates pass rows 1 and 2; best row-1-passing ratio
  1.122; the benched candidates measure 1.122 / 1.117 against the baseline's
  1.113 (`sim/bn-substrate-tank/README.md` "Candidate re-tune (#93)").
- The one screen-arithmetic pass (`p1`, 600 cells/side) is rejected as an
  assessed limitation, not a measurement.
- The current netlist's band centre is 4.05 GHz (endpoint mean; row 1 floor
  4.5 GHz). The corrected-topology screening smoke oscillates at 4.19 GHz
  (`sim/oscillator-core/records/20261010-060510-edf5eb5-surrogate-corrected.md`;
  screening only, grades no row).

`spec/README.md` requires a superseding decision record for a spec revision,
and `CLAUDE.md` forbids agents relaxing the ratified spec to make results
pass. A search of open and closed issues found no tracker for this decision
(#184 is it), so the downstream blocked work (#50, #53, #59, #62, #94) is
being prepared against a netlist whose ratified targets it cannot meet.

### Required Cmax/Cmin for row 2, with arithmetic

Notation: `r` = varactor-cell `Cmax/Cmin`, in oscillator coordinates (`Cmin`
at Vctrl = 0, the high-frequency end; `Cmax` at Vctrl = 3.3 V, the
low-frequency end; the bench's `V_rec = 3.3 - Vctrl` flip, see
`sim/bn-substrate-tank/README.md:27`); `V` = varactor capacitance at the
`Cmax` end, Vctrl = 3.3 V (junction included); `F` = all
fixed tank capacitance (MIM + parasitics); `x` = 1/`r`. Constant L, so
`f ~ 1/sqrt(C)`. Row 2 needs f_max/f_min >= 1.15, i.e. a capacitance ratio

    R = 1.15^2 = 1.3225

and the ratio of tank capacitance is (F + V)/(F + x V) >= R. Solving:

    F <= V (1 - R x)/(R - 1) = V (1 - 1.3225/r)/0.3225        (1)
    r >= 1 / ((1 + f)/R - f),  f = F/V                         (2)

Checks of (1) against the two records that already state numbers:

- DR-003 §Decision 2 convention (`V` = the `Cmax` end, DR-001 `r` = 1.88;
  DR-003, and target-spec row 2's condition cell that quotes it, write that
  end as "Vctrl = 0". There is no second device: it is the same `mos_small`
  cell, and DR-005 changed only the `bn` pin, which cannot flip C(Vctrl). The
  "Vctrl = 0" label is the characterization sweep's coordinate, where the
  sweep sat on the well with the gate at 0 V (`V_rec = 3.3 - Vctrl`, the flip
  cited above, `sim/bn-substrate-tank/README.md:27`). In oscillator
  coordinates (`design/vco.spice:6`, both gates on `VCTRL`, well on the tank
  node) that same `Cmax` end is Vctrl = 3.3 V. DR-003's denominator is
  therefore the same `Cmax` quantity; no DR-003 change is needed, and the
  spec row's "V at Vctrl=0" is read in the sweep coordinate, not edited here):
  (1 - 1.3225/1.88)/0.3225 = **0.920**, reproducing "F <= 0.92·V". Good.
- At F = 0, row 2 requires `r >= 1.3225`. The nominal bn=substrate surrogate
  A/B tank simulation (TT, cap_typ, 27 °C) gives resonances of 4.27470 GHz at Vctrl = 0
  and 3.84202 GHz at 3.3 V. Using the fitted L(f) and MIM capacitance, the
  screen infers effective per-cell capacitances of 14.07 fF and 18.99 fF,
  respectively. Their estimated ratio rounds to **1.350**.
  [Screen calibration record](../../sim/bn-substrate-tank/records/20261009-2100-2eb3659-candidate-screen/selfcheck.json)
  The F = 0 tuning ceiling is sqrt(1.350) = **1.162**, as `design/README.md`,
  "Re-tune against the corrected netlist (#93)", states. Row 2 passes only in
  a 2 % sliver above the floor. That sliver is uncornered: the estimate is
  TT / cap_typ / 27 °C only, and the surrogate holds the MOS-core C constant
  over temperature by construction, so r = 1.350 carries no corner spread.
- Using the rounded r = 1.350 in (1) gives **F <= 0.0632·V**, where `V` is
  the bank capacitance at the Cmax end (18.99 fF per cell, Vctrl = 3.3 V).
  `design/README.md`, "Re-tune against the corrected netlist (#93)", quotes
  "F <= 0.085 V" and 0.0848 x (300 x 14.07 fF), both referenced to the
  **Cmin end** (14.07 fF per cell, Vctrl = 0). At that end, (1) gives a
  maximum fixed-C fraction of `(r - 1.3225)/0.3225`. Using the calibrated
  endpoint ratio (r ≈ 1.34983666) gives 0.08476484 ≈ **0.0848**. Rounding
  r to 1.350 first gives 0.08527132 ≈ **0.0853**. On DR-003's Cmax basis,
  the comparison with its 0.92 budget is 0.92 / 0.0632 = **14.6x** tighter.
  `design/README.md`'s "roughly an 11x tighter" is the same budget against the
  Cmin-end reference: 0.92 / 0.0848 = 10.9x. The two figures differ only in
  which end `V` is taken at.

Required ratio as a function of the fixed-C fraction (from (2)):

| F / V (`V` = `Cmax`, at Vctrl = 3.3 V) | required r | note |
|---|---|---|
| 0 | 1.3225 | structural floor |
| 0.02 | 1.331 | |
| 0.05 | 1.344 | |
| 0.0632 | 1.350 | nominal screen estimate at the limit (rounded) |
| 0.10 | 1.367 | |
| 0.227 | 1.427 | |
| 0.25 | 1.438 | |
| 0.50 | 1.577 | |
| 0.92 | 1.880 | DR-003's premise |

The stretch (1.20, R = 1.44) requires `r >= 1.44` even at F = 0.
With the screen's estimated cell ratio of 1.350, no F can reach the stretch.

Absolute scale (derived, not measured): row 7 gives C_tot of about 88.5 fF at
5 GHz band centre, so V is of order 90 fF; at r = 1.350 the F budget is about
5.6 fF, against the baseline's `cap_cmim` alone at 20.57 fF
(`design/README.md`, "Tank sizing, with its arithmetic"; the PDK's smallest
`cap_cmim` is about 2 fF at 1.14 um) before any HBT-pair parasitic or
routing. That is why the question
is not only "what ratio" but "what ratio at a fixed-C budget the layout can
plausibly meet": that budget is unmeasured and is the dominant unknown.

### What the junction does to the ratio (derived)

The effective cell is the intrinsic MOS core plus a roughly constant
junction capacitance J: 18.99 - 10.46 = 8.53 fF and 14.07 - 5.567 = 8.50 fF,
so J ~ 8.5 fF per `mos_small` cell (`sim/varactor-characterization/README.md`
finding 1 for 10.46 / 5.567 fF; the effective 18.99 / 14.07 fF are in the
[screen calibration record](../../sim/bn-substrate-tank/records/20261009-2100-2eb3659-candidate-screen/selfcheck.json),
not in `sim/bn-substrate-tank/README.md`). J is about 1.53 x the intrinsic `Cmin`. A constant
additive J maps `r_eff = (r_int + j)/(1 + j)` with j = J / `Cmin_int`:
1.88 -> 1.348 (close to the screen estimate of 1.350). **If** j were unchanged for
another geometry (an assumption, not a measurement; J scales with well area
and that area-to-intrinsic-C relation is unknown for other `w`, `l`, `Nx`),
`mos_mid`'s 2.08 would map to 1.427. That is the only reason option (b) is
worth a bounded characterization: the ratio is geometry-dependent in the
intrinsic device and the junction is not obviously proportional.

## Decision

Ratified 2026-11-26 (operator, on #198), with the threshold set in Decision 1.

1. **Adopt option (b) as the first, bounded step.** Issue #198 measures
   `Cmax`, `Cmin`, J, `r_eff` and Q at 5 GHz for its four representative
   `sg13_hv_svaricap` geometries (legal unit-cell dimensions: `w` 3.74-9.74 um,
   `l` 0.3-0.8 um, `Nx` 1-10). The `klt sim` batch campaign pairs the
   bn = substrate measurements with the bn-tied reference. Both use the
   IHP-Open-PDK v0.3.0 inputs pinned in `sim/pdk.json`, the OSDI `mosvar`
   core and the run-local correction from #169. Use private model copies
   prepared by `sim/tools/svaricap_overlay.py` for every corner. It changes
   only `dsubw`'s `vj` from 0.1 to 0.3357 in
   `sg13g2_svaricaphv_mod.lib` and its mismatch counterpart. Record the
   original and overlaid SHA-256 digests and the digest of the loaded OSDI
   artifact.

   Run all 270 corners and retain the observed status, measurements and raw
   diagnostics for each. A valid finite +125 C result is recorded as `ok`
   with its values. An observed model failure such as a `dsubw` NaN is
   `MODEL-ERROR`. Collection and coverage errors retain their own statuses
   under #198. **All +125 C rows**, including finite ones, are excluded from
   both clearing and failing this screen. [Operator ruling](https://github.com/2AMLogic/sg13g2-vco/issues/198#issuecomment-7183708640)

   A cell **clears** iff its worst `r_eff` across the required -40 and +27 C
   corners, with the *measured* J, meets `r_eff >= 1.427` (F/V = 0.227,
   `V` taken at the `Cmax` end, Vctrl = 3.3 V; i.e. a fixed-C budget of
   ~20.5 fF at V ~ 90 fF, the size of the
   baseline's `cap_cmim` alone) **and** the bank meets row 5 (loaded Q >= 6
   by DR-003's 1/Q rule, parallel small cells) **and** the resulting centre
   can be brought into row 1 by cell count/MIM. The operator set this
   threshold at ratification, before any measurement, in place of the
   proposed 1.367 (F/V = 0.10, ~9 fF): a layout could not meet a fixed-C
   budget below the MIM it already carries.
2. **If a cell clears**, #198 identifies it and records the Q and centre
   calculations. A separate design issue owns the schematic retune around
   that candidate under the existing row-1 and row-2 targets.
3. **If none clears with complete valid coverage of the required corners**,
   this record's fallback is option (a). Incomplete required measurements
   leave the decision open. Proposed supersession text for row 2 (not
   applied): "Row 2 (tuning range), for the substrate-`bn`
   `sg13_hv_svaricap` of DR-005: target f_max/f_min >= X,
   stretch >= Y, across 0.0-3.3 V, band-centre referenced; X and Y fixed by
   the operator from system need, not from measured results." This record
   does **not** pick X. For orientation only, the measured baseline tuning
   ratio is 1.113-1.122 and the F = 0 ceiling for the current cell is 1.162.
   A bound chosen to be just under what was measured would be a relaxation
   made to pass; the number needs a requirement behind it, and this block has
   no PLL-embedded consumer to supply one (target-spec row 3: "not
   PLL-embedded").
4. **Option (c) stays out of scope for v1** (DR-001 excluded band switching
   and a larger-ratio varactor; DR-001 §"Band-switching capacitor bank" names
   a trigger to revisit that this shortfall arguably meets, so (c) is
   deferred to an operator call, not rejected on the merits).
5. **Row 1 is treated separately from row 2.** The benched `n14` retune puts
   the endpoint-mean centre at 4.50 GHz (row 1's floor, no margin) and `n12`
   at 4.77 GHz at ratio 1.117, so row 1 is plausibly recoverable by a retune
   even if row 2 is not. Nothing here proposes a row-1 change.

## Alternatives considered

- **(a) Supersede row 2 now** (`design/README.md`, "Re-tune against the
  corrected netlist (#93)"). Not chosen first:
  the evidence does not yet exclude every geometry. The bn=substrate tank
  screen estimates a ratio of 1.350 for `mos_small` alone.
  The other three DR-001 geometries (`sim/varactor-characterization/README.md`
  finding 1: `mos_mid` 2.08, `mos_large`/`mos_xlarge` 1.88) have only the
  bn-tied ratio. Relaxing a ratified row on a one-device sample would be the
  "relax to pass" move `CLAUDE.md` forbids. It remains the stated fallback.
- **(b) Characterize an in-between inductor and a larger-ratio cell at
  bn = substrate.** Chosen as the bounded first step, narrowed to the
  varactor half. The inductor half is already searched: the `p11`/`p13`/`p1`
  envelope (`.../records/20261009-2100-2eb3659-candidate-screen/
  envelope-p11-p13-p1-mim1p14.csv`) shows ratio is limited by the cell's C
  swing, not by L; `p1` is rejected on row 5 (EM Q 6.46 vs 10.28 for `p11`,
  `sim/inductor-model/em-extraction/records/
  20260910-052657-3896421-em-vs-analytic.csv`). Further inductor work adds
  little until a cell with a larger `r_eff` exists.
- **(c) Change topology** (band switching / larger-ratio varactor;
  `spec/decision-records/DR-001-tuning-mechanism.md`). Out of scope for v1.
  Also: the issue text names `sg13_lv_svaricap`, but the PDK ships only
  `sg13_hv_svaricap` in `sg13g2_svaricaphv_mod.lib`. `sg13_lv_svaricap`
  appears only as an output-file prefix in the PDK's
  `sp_svaricap_test.sch`, whose instance is `sg13_hv_svaricap`. There is no
  low-voltage varactor model to substitute, so the "larger-ratio varactor"
  of (c) is not an available part. DR-005's other idea, an isolated-well
  structure to recover a floating `bn`, would trade the J capacitance for a
  deep-n-well-to-substrate junction, and it is a layout change DR-005
  already declined.
- **Edit `spec/target-spec.md` in this PR.** Rejected: ratification is the
  operator's, `spec/README.md` makes the grader-agreement gate part of the
  same change, and `.github/scripts/check-spec-change-has-dr.sh` would
  correctly require a ratified record.

## Consequences

Dependencies on the outcome:

- **#94** (regenerate `design/run_elaborate.sh`, `sim/oscillator-core`,
  `sim/phase-noise` for the post-#79 netlist; blocked on OSDI paths). Under
  (b)-success the schematic changes (cell count/geometry/MIM), so regenerating
  against today's netlist would spend its fleet and unblock effort on a
  netlist that is about to change: sequence #94 after the design retune. Under
  (a) the netlist can stand, and #94 may proceed unchanged. The surrogate
  smoke (#179) is screening only and does not substitute.
- **#50** (graded row-10/11 PVT grid, ~180 CPU-hours, row 1/2/3/6/8 verdicts).
  It grades against whatever row 2 says at run time. Running it before this
  is resolved yields a row-1 and row-2 FAIL that is already known, at full
  cost. It should wait for the final netlist. Under (a) it grades against the
  superseding bound, and the grader constants must be updated in the same PR
  as the ratified supersession (`spec/README.md` "Updating after an
  authorized spec revision").
- **#53** (graded phase-noise grid, row 4). The carrier moves with any retune
  (4.05-4.19 GHz now vs 5.0 GHz centre); the row-4 estimate and the ISF
  impulse spacing depend on it, and the Q of the retuned bank enters the
  Leeson bracket. Run against the final netlist; the +0.5 to +5.5 dB
  inference in DR-005 is not a measurement.
- **#59 / #62** (layout / LVS). Unaffected only if the schematic is unchanged.
  Option (b)-success changes the varactor geometry and cell count and so the
  layout; option (a) does not.
- **Row 3 is coupled to row 2.** Its |Kvco| floor (381 MHz/V) is derived
  from row 2's 15 % (5.0 GHz geometric centre, x 0.9 coverage / 1.65 V:
  5 (sqrt(1.15) - 1/sqrt(1.15)) x 0.9 / 1.65 = 381 MHz/V). Under (a) it must be
  re-derived, not carried: e.g. 1.10 gives 260 MHz/V; the baseline's 1.113
  gives 292 MHz/V. (Illustrations of the dependency, not proposed values.)
- **Bad consequences.** (b) costs a characterization that may find nothing,
  and it is bounded to the shipped model's range; the J-transfer assumption
  above may be false, in which case the answer is (a) with little lost.
  Cell-scaling (cells in parallel keep per-cell C and Q) is assumed, not
  proven, outside the calibrated 12-16 cell range. PR #169 closed #95. The
  corrected passive-tank smoke measured 4.30870 GHz at +125 C with a lumped
  R-C stand-in for the MOS core. Issue #198 must measure its own OSDI rows.
  Its +125 C results are evidence only. Row 11 still requires +125 C for
  signoff. [Passive-tank smoke record](../../sim/bn-substrate-tank/records/20261010-overlay-smoke-b233273/README.md)
- **`sg13g2-lc-pll` consumes row 2 and row 3.** Its ratified DR-001 spec
  imports row 2 (its I2) and the row-3 |Kvco| floor (its I3) from this repo at
  VCO commit `17e49a8`, so a row-2 supersession (option (a)) or a row-3
  re-derivation reaches it. This does not supply a requirement for X and Y
  (its I2 lists no dependence beyond the window), but Decision 3's "no
  PLL-embedded consumer" is about this block's own spec, not about downstream
  imports.
- **Nothing is measured here.** No simulation was run. Every number above
  comes from committed records or arithmetic on them. The other geometries'
  bn = substrate ratios, the true fixed-C budget and the HBT-pair parasitics
  are still unmeasured.
- **Operator decisions made at ratification (2026-11-26):** the F/V clearing
  threshold is 0.227 (`r_eff >= 1.427`). Issue #198 is authorized to
  characterize the cells and report any clearing candidate for a separate
  design issue. **Still open:** on failure, the value of X and Y. Row 2 stays
  binding as written until a separate operator ruling sets them.
