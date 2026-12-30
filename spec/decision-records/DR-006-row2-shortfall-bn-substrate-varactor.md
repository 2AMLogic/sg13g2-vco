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
  "Re-tune against the corrected netlist (#93)", states. That ceiling is a
  constant-L figure only: with the fitted L(f) of the `p11` geometry (about
  5.46 nH to 6.06 nH across a 1.15x span centred at 5 GHz), the capacitance
  ratio needed for a 1.15 frequency ratio is 1.15^2 x 1.110 = 1.468, which
  r = 1.350 cannot reach even at F = 0 (see Amendment 2026-12-03).
  Candidate tank assessment therefore uses fitted-L(f) endpoints; the
  `r_eff >= 1.427` screening threshold of Decision 1 is unchanged. The
  constant-L 2 % sliver is not evaluated over corners: the estimate is
  TT / cap_typ / 27 °C only. The surrogate holds only the MOS core fixed; the
  junction J is the native `dsubw`. The screen's own table below gives
  **1.3349** for this cell at ss/+27 °C (sliver 2.1 % -> 0.9 %), and the
  cited A/B record moves the cap_typ tank ratio 1.1142 (-40 °C) -> 1.1126
  (27 °C), so r = 1.350 is a nominal point, not a corner-backed value.
- Using the rounded r = 1.350 in (1) gives **F <= 0.0632·V**, where `V` is
  the bank capacitance at the Cmax end (18.99 fF per cell, Vctrl = 3.3 V).
  `design/README.md`, "Re-tune against the corrected netlist (#93)", quotes
  "F <= 0.085 V" and 0.0848 x (300 x 14.07 fF), both referenced to the
  **Cmin end** (14.07 fF per cell, Vctrl = 0). At that end, (1) gives a
  maximum fixed-C fraction of `(r - 1.3225)/0.3225`. Using the calibrated
  endpoint ratio (r ≈ 1.34983666) gives 0.08476484 ≈ **0.0848**. Rounding
  r to 1.350 first gives 0.08527132 ≈ **0.0853**. On DR-003's Cmax basis,
  the comparison with its 0.92 budget is 0.92 / 0.0632 = **14.6x** tighter.
  On a common `Cmin` basis DR-003's budget is 1.88 x 0.9195 = 1.729 x `Cmin`,
  and 1.729 / 0.0848 = 20.4x. That factor is reference-dependent, not a
  cleaner like-for-like figure than 14.6x: the two `Cmin`s are different
  capacitances (DR-003's intrinsic 5.567 fF vs the effective 14.07 fF). In
  absolute terms the amendment's check 2 gives about 8x (76.9 fF -> 9.6 fF at
  16 cells/side). `design/README.md`'s "roughly an 11x tighter"
  (0.92 / 0.0848 = 10.85x) is a mixed-reference quotient: DR-003's
  `Cmax`-referenced 0.92 divided by the `Cmin`-referenced 0.0848. This record
  uses the Cmax convention throughout, and the F/V table and Decision 1 assume it.

Required ratio as a function of the fixed-C fraction (from (2)); this table is
constant-L only. On the fitted L(f) the required ratio is 1.468 at F = 0, and
r = 1.350 misses it at any F:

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
not in `sim/bn-substrate-tank/README.md`). Each difference pairs by device
state, not by control voltage, because the two sources sweep the gate-to-well
voltage `Vgb` in opposite senses: the standalone characterization drives `W`
and `bn` as the control node with the gates at 0 V, so its `Cmax` 10.46 fF is
at Vctrl = 0 and its `Cmin` 5.567 fF at Vctrl ≈ 2.4-3.3 V, whereas the
bn=substrate tank deck drives the gates from `Vctrl` with `W` on the tank node
and `bn` grounded, so its `Cmax` 18.99 fF is at Vctrl = 3.3 V and its `Cmin`
14.07 fF at Vctrl = 0 V. `18.99 - 10.46` is therefore `Cmax` less `Cmax` (the
accumulation end of each sweep) and `14.07 - 5.567` is `Cmin` less `Cmin` (the
depletion end); the reason is the testbench wiring:
`sim/varactor-characterization/README.md` §"Bias convention" (the standard
accumulation-varactor tuning scheme).
J is about 1.53 x the intrinsic `Cmin`. A constant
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
  (its I2 and I3 list no dependence beyond the window), but that repo's I6
  budgets about 2.1 fF of added tank load, roughly 37 % of this record's
  ~5.6 fF F budget, which is the stated dominant unknown. Decision 3's "no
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

---

## Amendment 2026-12-03: "none clears" routes to design work, not a row-2 relax; candidate screen before any corner campaign

- **Status**: **proposed** 2026-12-03. It binds row-2 and DR-006 work only once
  the PR carrying it has merged with Judge review, EE-key and market-key
  assent at its head, and the operator's disposition recorded on that PR (the
  ratification-via-PR path DR-003 §"Ratification note" records). Until then
  Decisions 1 and 3 above stand as ratified on 2026-11-26.
- **Authority**: operator ruling `r24-vco-dr006` (attended `/fleet:decide`
  round 20261203-r24, option 1): *"none clears" leads to design work, not a
  relax.* Row 2 stays binding as written. Issue #534.
- **Supersedes on merge**: Decision 3's **route** (the option (a) row-2
  supersession and its proposed X/Y text are withdrawn as the fallback) and
  Decision 1's **inventory** (the four record geometries as the campaign's
  measurement set). Decision 1's **clearing rule** is kept unchanged: worst
  `r_eff` over the required -40 and +27 C corners, with the measured J, >=
  1.427, **and** row 5 by DR-003's rule, **and** a centre that reaches row 1;
  all +125 C rows are reported and excluded from both clearing and failing.
  Decisions 2, 4 and 5 are untouched. This amendment edits nothing above this line.
- **Written by**: Builder agent, issue #534.

### Two reference checks

1. In the substrate-connected small-cell tank, the effective cell is 18.99 fF
   at oscillator Vctrl = 3.3 V and 14.07 fF at 0 V. Their ratio, **1.350**,
   misses 1.427 regardless of the fixed tank capacitance F.
2. For the historical **well-tied** bank of 16 small cells per side,
   V = (16/2) × 10.4522 = **83.62 fF**. At the clearing threshold,
   0.227V = **18.98 fF**, below the 20.57 fF baseline MIM. For the same
   count wired to substrate, V ≈ 8 × 18.99 = **151.9 fF** and 0.227V
   would be **34.5 fF** *if* that cell reached 1.427. At the screen's
   estimated 1.350 (a nominal screen estimate, not a measurement), equation (1)
   instead allows 0.0632V, about **9.6 fF**.
   Use each bank's own effective capacitance and ratio for its budget.
   [Tank sizing and tank A/B calibration](../../design/README.md)

### Screening method

Run `python3 -I sim/tank-screen/dr006_screen.py --table` to reproduce the
candidate calculations or `--selfcheck` for the reference values. All tank
results below are small-signal predictions. No new simulation was run.

- **Core.** The well-tied record measures parallel capacitance and loss at
  each bias and frequency. Reconstruct its admittance using B = 2πfC and
  G = B/Q. Interpolate G and B on the fitted inductor's frequency grid,
  anchoring 5 GHz with the dense sweep's scalar at the same bias. The two
  bias columns throughout are in oscillator order **3.3 V / 0 V** (record
  0 V / 3.3 V). Preserve that order even when the susceptances reverse.
  For example, the large core measures 489.26 / 260.76 fF at 1 GHz and
  **80.8404 / 119.004 fF at 5 GHz**. [Scalar record](../../sim/varactor-characterization/records/20260909-231619-de50891.csv) · [Frequency sweeps](../../sim/varactor-characterization/records/20260909-231619-de50891-curves)
- **Junction.** With the well at 3.3 V DC and bn on substrate, the card's
  dominant sidewall capacitance is J = cjp × pj × (1 + 3.3/php)^(-mjsw),
  or 0.6466 fF/µm of well perimeter. The deck gives
  `pj = 2 × [Nx × (0.38µ + l) + 1.11µ + Ny × (w + 0.97µ)]` and
  `rsubw = (0.2596 / sqrt(Nx^0.6952)) / (w + 0.0009212)` (lengths in m).
  Add the **series R-J admittance**, 1/(rsubw + 1/(jωJ)), in parallel with
  the core. For small/mid/large, J is 8.41/15.26/30.55 fF and rsubw is
  281/173/125 Ω per unit. Xlarge contains four large units in parallel,
  preserving their Q. The small-cell A/B calibration implies 8.50–8.54 fF.
  Only that geometry has this substrate cross-check. The screen applies
  nominal card parameters at every corner. Final clearing requires
  measured substrate-connected endpoints and J. [Decks](../../sim/bn-substrate-tank/records/20261009-002323-383f22e/decks) · [Parallel-bank evidence](../../sim/varactor-characterization/README.md)
- **Tank.** N identical cells per side present N/2 cells at the differential
  port. At each endpoint find the first inductive-to-capacitive zero of
  Im[1/(2 Z_p11(f)) + (N/2) Y_cell(f) + jωF], interpolated on the committed
  0.30–8.00 GHz grid within the validated fit. Report the arithmetic mean
  of the two resonances and their larger/smaller ratio. At 5 GHz, DR-003's
  loss rule gives 1/Q_loaded = 1/Q_L + G_cap/B_cap, with Q_L = 10.2804
  (raw EM), G_cap = (N/2) Re(Y_cell) + ωF/140 and
  B_cap = (N/2) Im(Y_cell) + ωF. Use the lower of the two endpoint Qs.
  This approximation omits the HBT pair and large-signal loading.
  [p11 fitted impedance and measured Q](../../sim/inductor-model/em-extraction/records/20260910-052657-3896421-em-vs-analytic.csv) · [DR-003 row 5](DR-003-target-spec-ratification.md)
- **Fixed C.** Baseline F = 25.71 fF combines the 20.57 fF MIM and an
  estimated 5.14 fF parasitic from the pre-#79 elaboration. The minimum
  legal MIM (1.14 µm, 2.13 fF) with that same estimate gives 7.27 fF.
  Both are layout scenarios. F = 0 and the integer-fF grid are sensitivity
  checks. Extraction must establish the fixed capacitance of a retune.

### Recorded geometries

The table gives per-cell effective capacitances Im(Y_cell)/ω at 5 GHz. The
worst directed ratio covers both endpoints at all five MOS sections
(`tt`, `ss`, `sf`, `fs`, `ff`) at −40 and +27 °C. Missing either
endpoint or its curve makes that geometry's screen incomplete.

| Geometry (w/l in µm, Nx) | TT/+27 °C per cell, 3.3 V / 0 V (fF) | Directed ratio | Lowest directed ratio and corner |
|---|---:|---:|---|
| small (3.74/0.30, 1) | 18.81 / 13.93 | 1.3506 | 1.3349, ss/+27 °C |
| mid (6.00/0.55, 4) | 113.56 / 67.03 | 1.6940 | 1.6719, ss/+27 °C |
| large (9.74/0.80, 10) | 110.95 / 149.11 | 0.7441 | 0.7219, ff/−40 °C |
| xlarge (4 × large) | 443.80 / 596.45 | 0.7441 | 0.7219, ff/−40 °C |

**Candidates 1–7.** Each row uses one integer N/side, one F and the same
wiring (gate on VCTRL, well on tank, bn on substrate). The search covers
N = 1…400. For each F the tool displays the in-band bank nearest 5 GHz,
or N = 1 if none is in band. “0.227V” is the hypothetical budget at the
threshold, using the larger endpoint capacitance of *this bank*. The next
column uses its **actual** directed ratio in equation (1). “None” means
the directed tank ratio cannot reach 1.3225 even at F = 0. Values are TT/+27 °C.

| # | Cell | N/side | F (fF) | Bank 3.3 V / 0 V (fF) | 0.227V (fF) | Eq. (1) F_max (fF) | Centre (GHz) | Endpoint ratio | Loaded Q |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | small | 11 | 0 | 103.47 / 76.61 | 23.49 | 6.67 | 4.975 | 1.1161 | 6.83 |
| 2 | small | 10 | 7.27 | 94.06 / 69.64 | 21.35 | 6.06 | 4.990 | 1.1058 | 7.02 |
| 3 | small | 8 | 25.71 | 75.25 / 55.72 | 17.08 | 4.85 | 4.941 | 1.0822 | 7.51 |
| 4 | mid | 1 | 25.71 | 56.78 / 33.52 | 12.89 | 38.61 | 5.423 | 1.1190 | 3.07 |
| 5 | mid | 2 | 7.27 | 113.56 / 67.03 | 25.78 | 77.22 | 4.849 | 1.2094 | 2.46 |
| 6 | large | 1 | 25.71 | 55.48 / 74.56 | 16.92 | None | 4.943 | 1.1119 | 0.71 |
| 7 | xlarge | 1 | 25.71 | 221.90 / 298.23 | 67.70 | None | 2.203 | 1.1329 | 0.55 |

**Why the four miss.** Small fails the measured device threshold. Mid
passes it in the card calculation, but its 5 GHz core Q is 2.73 at oscillator 3.3 V. Row 2 needs a varactor share of
at least 59.5% and row 5 allows at most 19.4% at nominal Cmax. This
contradiction holds for every N and F in that 5 GHz loss model. For
large and xlarge, even reversing the endpoint order gives only 1/0.7441
= 1.344 at nominal. With that favorable order the shares needed and
allowed are 95.3% and 6.7%. A single large cell per side **can** reach the
centre window at baseline F. Its resonances at oscillator 3.3 V and 0 V
are 5.204 and 4.681 GHz. Its loss and tuning still miss. These are
specific limits on this wiring, model and set of four geometries.

### Other design candidates

| # | Candidate | Prediction or bound | Disposition |
|---|---|---|---|
| 8 | Reduce fixed C, same cells/wiring | F changes the tank ratio and leaves the device ratio unchanged. For small on p11, the **sampled** maximum is 1.12387 (N = 14/side, F = 0, centre 4.544 GHz), over in-band N = 1…400 and F = 0…20 fF in 1 fF steps. | Unsampled F has no certified resonance bound here. Changing F alone cannot clear small's device threshold or mid's incompatible nominal shares. |
| 9 | Small on an ideal constant L, N = 11/side | At F = 0 the frequency ratio is √1.3506 = 1.162. Equation (1) permits 6.67 fF for row 2, below the 7.27 fF layout estimate. | Its device ratio still misses. A different inductor and extracted parasitics require their own resonance and loss calculation. |
| 10 | Gate on tank, well on Vctrl | The core sees positive gate-to-well bias. The committed sweep does not cover that polarity. | Open. A bias sweep and a specified bank and fixed load are needed for range, centre and Q. |
| 11 | Vary well DC bias while coupling RF into the well | For small, the card's electrostatic sidewall J varies from 14.52 to 8.41 fF over 0–3.3 V reverse (1.73× for J alone). The present circuit holds the well at 3.3 V DC. | An alternative RF/DC bias network is possible. Its loading, achievable bias, bank ratio and Q remain open. |
| 12 | Antenna diodes as the tunable bank, fixed background C | The 5 GHz share check below fails at nominal for both sizes of both devices over the recorded biases, independent of the count. | No bank clears those two gates in this model. |
| 13 | Switched fixed-C bands | Adjacent intervals must overlap. For example, 4.5–5.0 and 4.9–5.4 GHz jointly cover 1.20×, although each band spans less than 1.15×. | DR-001 excludes switching in v1. An actual design would need overlap at corners and specified switch loss. |

**Candidate 12 at 5 GHz.** For each diode take the most favorable capacitance
ratio r and highest Q over all nine measured TT/+27 °C biases, allowing
them to occur at different biases to give the diode the benefit of both.
At Cmax the minimum tunable share for equation (1) is
s = (1 − 1/1.3225)/(1 − 1/r). With Q_L = 10.2804 and Q_fixed = 140, row 5
requires 1/Q_L + s/Q_diode + (1−s)/140 ≤ 1/6. The two share intervals
are disjoint even on this optimistic basis. [Diode record](../../sim/varactor-characterization/records/20260909-231619-de50891.csv)

| Record key | Cmin–Cmax (fF) | r | Best Q | Share needed | Share allowed |
|---|---:|---:|---:|---:|---:|
| dasm | 0.163–0.205 | 1.255 | 0.330 | 120.0% | 2.06% |
| dalg | 9.54–15.03 | 1.577 | 0.273 | 66.7% | 1.70% |
| dpsm | 0.225–0.328 | 1.460 | 0.443 | 77.4% | 2.77% |
| dplg | 16.35–25.88 | 1.583 | 0.399 | 66.2% | 2.49% |

**Candidates 14–18.** These legal intermediate geometries have no measured
core admittance. For the same substrate wiring, solving
`(r_int × C + J_parallel)/(C + J_parallel) ≥ 1.427` gives a conditional minimum core C at oscillator 0 V of
`J_parallel × (1.427 − 1)/(r_int − 1.427)`. Here J_parallel is Im(Y_J)/ω
at 5 GHz. The two illustrative intrinsic ratios are historical reference
values. Neither is established for a probe. Bank count, fixed-C headroom,
centre, tuning and loaded Q remain open for all five.

| # | Probe (w/l in µm, Nx) | Card J (fF) | Core C required at r_int = 1.8769 / 2.0783 (fF) |
|---|---|---:|---:|
| 14 | P1 (3.74/0.30, 2) | 9.29 | 8.78 / 6.06 |
| 15 | P2 (3.74/0.30, 3) | 10.16 | 9.61 / 6.64 |
| 16 | P3 (3.74/0.30, 4) | 11.04 | 10.44 / 7.21 |
| 17 | P4 (6.00/0.30, 1) | 11.33 | 10.65 / 7.35 |
| 18 | P5 (3.74/0.55, 1) | 8.73 | 8.24 / 5.69 |

### Decision (amended)

1. Under `r24-vco-dr006`, a shortfall returns to design work. Row 2
   remains binding at 1.15, with a 1.20 stretch. Any new X/Y bound needs
   a separate operator ruling supported by a requirement.
2. **#198 stays parked on #534.** Retire its proposed four-geometry,
   270-corner inventory and associated 1,080-device expectation on
   ratification. The nominal contradictions above justify holding that
   campaign. The operator sets any replacement inventory, counts, preflight
   expectations and fallback after reviewing the evidence.
3. **Permit a bounded device bench before campaign admission.** The operator
   may commission selected P1–P5 or another specified design with small as
   a control. Start with well-tied and substrate-connected admittance versus
   frequency and bias, including both endpoints at TT/+27 °C. This measures
   J and the loss tradeoff directly. A promising result justifies extending
   that bench to the remaining clearing corners. A missing datum stays open.
   For admission to the full #198 campaign, require one integer N per side
   and one layout-supported F that meet the 1.427 device threshold, the
   1.3225 tank-capacitance ratio, the 1.15 frequency ratio, loaded Q ≥ 6
   at 5 GHz and the 4.5–5.5 GHz endpoint-mean centre across the ten required
   corners. Report that bank, F and both oscillator-pin endpoints per
   corner. The screen's two positive F scenarios assume the estimated
   parasitic. Final clearance uses the measured substrate-connected cell.
   +125 °C is reported separately for this decision and remains required
   for row-11 product signoff.
4. A qualified campaign result identifies a cell for the separate design
   retune. A valid measured miss returns to design work. An empty list
   leaves unmeasured geometries open. A model-wide physical-limit finding
   requires exhaustive valid coverage of the legal configurations or a
   validated bound excluding at least one required gate for *every*
   remaining geometry and realizable bank/load. A topology-level finding
   also needs evidence for the proposed alternative bias networks.
5. Row 2's condition cell now names both voltage coordinates and attributes
   the 0.92V budget to DR-003's historical well-tied ratio of 1.88. The
   substrate-connected example uses 1.350 in the same constant-L equation.

### Device bench result (item 3, 2026-12-30)

Record [`20261230-042021-fec629a5-0593443c`](../../sim/varactor-characterization/records/20261230-042021-fec629a5-0593443c/README.md)
measured all 26 units at TT/+27 °C. At 5 GHz the directed substrate-connected ratio is 1.4775 (P1), 1.5383
(P2), 1.5649 (P3) and 1.4830 (P5), which meet 1.427; small (1.3506) and P4 (1.4198) miss. At oscillator
Vctrl 3.3 / 0 V the meeting cells' Q is 18.1 / 22.7, 11.5 / 18.3, 7.4 / 13.3 and 19.1 / 21.2. J is flat
over bias and matches the card's series-R figure. This is evidence for candidates 14–18 as devices only.
It admits no cell to the #198 campaign: item 3's bank, F, loaded-Q, centre and ten-corner gates are
unevaluated, and the decision above is unchanged.

### Consequences

The measured 4.05 GHz baseline centre and the best previously benched
row-1-passing retune ratio of 1.122 belong to different banks. Neither is
a product coverage claim. The market review places the 1.15 target among
single-band varactor comparisons spanning about 1.03–1.29. A demonstrated
limit below target would leave the requirement unmet and require design
work for a competitive product. The row-3 gain floor still derives from
the binding range. Loaded direct-drive swing, control curves, spectral
performance, pushing, power and full-temperature coverage retain their
existing measurement requirements. [Retune record](../../design/README.md) · [Market comparison at the reviewed head](https://github.com/2AMLogic/sg13g2-vco/pull/538#issuecomment-7390580499)
