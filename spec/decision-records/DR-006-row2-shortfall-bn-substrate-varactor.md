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
- **Supersedes**: none. It resolves the handoff `design/README.md:526`
  ("Decision needed (separate decision record; not made here)") left by the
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
- Floor with F = 0: `r >= 1.3225`. The measured bn=substrate cell is **1.350**
  (14.07 -> 18.99 fF effective, `design/README.md:480`), whose F = 0 ceiling
  is sqrt(1.350) = **1.162**, as the README states. Row 2 passes only in a
  2 % sliver above the floor.
- Same arithmetic at r = 1.350: F <= (1 - 0.97963)/0.3225 = **0.0632·V**, with
  `V` the Vctrl = 3.3 V (`Cmax`) capacitance. `design/README.md:526` writes this
  as "F <= 0.085 V" and `:503` as 0.0848 x (300 x 14.07 fF). Those are the same
  budget referenced to the **Cmin end** (14.07 fF): 0.0632 x 1.350 = 0.0853.
  The two statements agree numerically (0.0848 vs 0.0853 is the 1.3497 vs 1.350
  rounding) but use a different reference capacitance from DR-003's 0.92, so
  the "11x tighter" comparison is really 0.92 / 0.0632 = **14.6x** in a
  like-for-like (Cmax-referenced) convention. The qualitative conclusion is
  unchanged; this record uses the Cmax convention throughout.

Required ratio as a function of the fixed-C fraction (from (2)):

| F / V (`V` = `Cmax`, at Vctrl = 3.3 V) | required r | note |
|---|---|---|
| 0 | 1.3225 | structural floor |
| 0.02 | 1.331 | |
| 0.05 | 1.344 | |
| 0.0632 | 1.350 | measured cell: zero margin |
| 0.10 | 1.367 | |
| 0.227 | 1.427 | |
| 0.25 | 1.438 | |
| 0.50 | 1.577 | |
| 0.92 | 1.880 | DR-003's premise |

For the stretch (1.20, R = 1.44): `r >= 1.44` even at F = 0; the measured cell
cannot reach the stretch at any F.

Absolute scale (derived, not measured): row 7 gives C_tot of about 88.5 fF at
5 GHz band centre, so V is of order 90 fF; at r = 1.350 the F budget is about
5.6 fF, against the baseline's `cap_cmim` alone at 20.57 fF
(`design/README.md:112`; the PDK's smallest `cap_cmim` is about 2 fF at
1.14 um) before any HBT-pair parasitic or routing. That is why the question
is not only "what ratio" but "what ratio at a fixed-C budget the layout can
plausibly meet": that budget is unmeasured and is the dominant unknown.

### What the junction does to the ratio (derived)

The effective cell is the intrinsic MOS core plus a roughly constant
junction capacitance J: 18.99 - 10.46 = 8.53 fF and 14.07 - 5.567 = 8.50 fF,
so J ~ 8.5 fF per `mos_small` cell (`sim/varactor-characterization/README.md`
finding 1 for 10.46 / 5.567 fF; `sim/bn-substrate-tank/README.md` for the
effective values). J is about 1.53 x the intrinsic `Cmin`. A constant
additive J maps `r_eff = (r_int + j)/(1 + j)` with j = J / `Cmin_int`:
1.88 -> 1.348 (reproduces the measured 1.350). **If** j were unchanged for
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

- **(a) Supersede row 2 now** (`design/README.md:526`). Not chosen first:
  the evidence does not yet exclude every geometry. Only `mos_small` has been
  characterized at bn = substrate (the 1.35x in `sim/bn-substrate-tank/`);
  the other three DR-001 geometries (`sim/varactor-characterization/README.md`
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
  Decisions 2, 4 and 5 are untouched. Nothing above this line is edited.
- **Written by**: Builder agent, issue #534.

### Why the relax route could not stand

The EE-key review of the ratification PR (#465) found that Decision 1's
clearing screen has an empty feasible set over the four geometries it names,
from committed evidence alone, so Decision 3 decided a relax before any
campaign ran. Two reference checks, reproducible with
`python3 -I sim/tank-screen/dr006_screen.py --selfcheck`:

1. The substrate-connected small cell is 18.99 / 14.07 fF effective
   (`design/README.md:526`), **1.350**, below the 1.427 threshold.
2. The historical differential bank is 8 x 10.4522 fF = **83.62 fF** at Cmax
   (`design/README.md:344`), not the ~90 fF the record assumed. At F/V =
   0.227 that leaves **18.98 fF** for fixed C, below the baseline `cap_cmim`
   alone (20.57 fF) before any parasitic. The 1.427 threshold therefore does
   not buy the budget it was set for.

The operator's answer to that finding is the ruling above: the shortfall is
design work.

### The junction's geometry law (resolves the Context's open assumption)

The Context assumed the small cell's junction fraction j = J / `Cmin_int`
might transfer to other geometries, and flagged that as unmeasured. The
committed PDK card answers it. Every bn-substrate deck carries the
`sg13_hv_svaricap` well parasitics verbatim
(`sim/bn-substrate-tank/records/*/decks/*.spice`;
`sim/tools/svaricap_overlay.py`): a native `dsubw` diode with
`cjo = 1.444E-15 vj = 0.1 m = 0.1052 cjp = 1.117E-09 php = 0.457
mjsw = 0.2595`, `pj = 2 x [(Nx (0.38u + l) + 1.11u) + Ny (w + 0.97u)]`, in
series with `rsubw = (0.2596 / Nx^0.6952) / (w + 0.0009212)`.

- **J is sidewall.** In the committed runs the well sits on the tank node at
  3.3 V DC, so the junction sees a constant 3.3 V reverse bias whatever
  Vctrl is: J is a constant added to the cell, and it does not tune. The area
  term is `cjo x area` with area in m^2 (about 1e-26 F); the capacitance is
  `cjp x pj x (1 + 3.3/0.457)^-0.2595` = **0.6466 fF per um of well
  perimeter**. The #95 overlay changes `vj` only, so J is the same with and
  without it.
- **Cross-check on the one calibrated cell.** `mos_small` (w 3.74, l 0.30,
  Nx 1): pj = 13.00 um, J = **8.41 fF** by the card; the tank A/B record
  (`sim/bn-substrate-tank/records/20261009-002323-383f22e/`) implies 18.99 -
  10.45 = 8.54 and 14.07 - 5.57 = 8.50 fF. Agreement 1.1-1.6 %.
- **Consequence.** J scales with perimeter while the core scales with gate
  area, so j **falls** as the cell grows: 1.51 (`mos_small`) -> 0.29
  (`mos_mid`) -> 0.12 (`mos_large`) at the `Cmin` end. The larger cells pass
  the 1.427 device ratio comfortably (below); what fails for them is row 5.

### Screen (arithmetic on committed inputs; no simulation was run)

Reproduce with `python3 -I sim/tank-screen/dr006_screen.py --table`. Every
input below is a committed record; the labels are **[M]** measured in a
committed record, **[C]** computed from the committed PDK card, **[A]**
arithmetic on those, **[E]** estimate.

Inputs at tt / 27 C unless a bound is named.

| input | value | source |
|---|---|---|
| Intrinsic core `Cmax` / `Cmin`, bn tied to the well [M] | `mos_small` 10.4522 / 5.5690 fF (5 GHz); `mos_mid` 110.98 / 53.40 (1 GHz); `mos_large` 489.26 / 260.76 (1 GHz); `mos_xlarge` 4 x `mos_large` | `sim/varactor-characterization/records/20260909-231619-de50891.csv`, tt, 27 C; 1 GHz where the 5 GHz extraction is loss-dominated (Q < 10) |
| Intrinsic core Q at 5 GHz, `Cmax` end [M] | 44.79 / 2.73 / 0.39 / 0.39; worst over -40 and +27 C x 5 sections 42.68 / 2.60 / 0.37 (`ff`, -40 C) | same record, `q_5ghz` |
| Junction J [C] | `mos_small` 8.41 fF (pj 13.00 um, `rsubw` 281 ohm, Q_J 13.5); `mos_mid` 15.26 (23.60 um, 173 ohm, 12.1); `mos_large` 30.55 (47.24 um, 125 ohm, 8.3); `mos_xlarge` 4 x 30.55 | the card above, at 3.3 V |
| Inductor `p11` [M] | Q 10.28 at 5 GHz (raw EM); `l_fitted`(f) per side | `sim/inductor-model/em-extraction/records/20260910-052657-3896421-em-vs-analytic.csv` |
| Fixed C | baseline F = 25.71 fF (`cap_cmim` 3.65 um 20.57 fF [M] + 5.14 fF parasitic, from the pre-#79 elaboration's F = 25.5-25.9 fF [M]); floor F = 7.27 fF (smallest legal MIM 1.14 um = 2.13 fF [C] + the same 5.14 fF [E]) | `design/README.md` "Tank sizing", "Row 2" |

Rules, all as ratified: row 2 needs (F + V)/(F + V/r) >= 1.3225 (eq. 1 above
for the constant-L budget); row 5 needs loaded Q >= 6 at 5 GHz by DR-003's
`1/Q ~ sum(share/Q)` with the inductor, the core, the junction (`1/(w rsubw
J)`) and the fixed C (Q 140) as shares of the tank capacitance at the
`Cmax` end; row 1 needs the endpoint-mean centre in 4.5-5.5 GHz. The realised
ratio uses the EM-fitted `p11` L(f) in the self-consistent lumped solve of
`sim/tank-screen/tank_screen.py`, calibrated on the 16-cell bn-substrate bench
(model 1.109 against the record's 1.113 at 27 C). Differential bank: N cells
per side present N/2 cells' worth to the differential port.

**Effective cell with the junction** [A]: `r_eff` = (`Ccore_max` + J) /
(`Ccore_min` + J).

| cell | C_eff `Cmax` / `Cmin` (fF) | `r_eff` tt/27 C | `r_eff` worst, -40/+27 C x 5 sections | device ratio >= 1.427 |
|---|---|---|---|---|
| `mos_small` | 18.86 / 13.97 | **1.3494** | 1.3338 (`ss`, 27 C) | **fails** |
| `mos_mid` | 126.24 / 68.66 | 1.8386 | 1.8048 (`ss`, 27 C) | passes |
| `mos_large` | 519.81 / 291.30 | 1.7844 | 1.7677 (`ss`, 27 C) | passes |
| `mos_xlarge` | 2079.24 / 1165.20 | 1.7844 | 1.7677 (`ss`, 27 C) | passes |

The worst required corner is `ss` at +27 C for every cell: the core ratio
falls with temperature (1.931 at -40 C, 1.877 at 27 C, `mos_small`, tt), so
+27 C, not -40 C, sets the ratio bound. Q is set by `ff` at -40 C.

**Candidates.** One row per candidate. "Row-1 bank" is the integer N per side
whose centre lands nearest 5.0 GHz at the stated F. F_max is eq. (1) at the
bank's own V. "Share" is the varactor's fraction of the tank capacitance at
the `Cmax` end: row 2 needs at least the first figure, row 5 allows at most
the second.

| # | candidate; wiring; bank; F assumed | C_eff `Cmax` / `Cmin`, bank (fF) | `r_eff` | fixed-C headroom | loaded Q, 5 GHz | row-1 centre, `p11` | result |
|---|---|---|---|---|---|---|---|
| 1 | `mos_small` 3.74/0.30/Nx 1; gates on `VCTRL`, well on tank, bn = 0; N = 11/side; F = 0 (end of the F axis) | 103.7 / 76.9 | 1.3494 (worst 1.3338) | F_max/V = 0.062, but no F >= 0 realises row 2 | 7.0 | 4.99 GHz; ratio 1.116 (const-L 1.162) | **ruled out**: device ratio, row 2 |
| 2 | same cell; N = 10/side; F = 7.27 fF (floor) | 94.3 / 69.9 | 1.3494 | F_max 5.8 fF < 7.27 | 7.2 | 5.00 GHz; 1.105 | ruled out: device ratio, row 2 |
| 3 | same cell; N = 8/side; F = 25.71 fF (baseline) | 75.4 / 55.9 | 1.3494 | F_max 4.7 fF | 7.5 | 4.95 GHz; 1.082 | ruled out: device ratio, row 2 |
| 4 | `mos_mid` 6.00/0.55/Nx 4; same wiring; N = 1/side; F = 25.71 fF | 63.1 / 34.3 | 1.8386 (worst 1.8048) | F_max/V = 0.870 -> 54.9 fF | **3.0** | 5.35 GHz; 1.144 | **ruled out**: row 5 |
| 5 | `mos_mid`; N = 2/side; F = 7.27 fF | 126.2 / 68.7 | 1.8386 | F_max 109.9 fF | **2.4** | 4.78 GHz; 1.237 | ruled out: row 5 |
| 6 | `mos_large` 9.74/0.80/Nx 10; N = 1/side (the minimum) | 519.8 / 291.3 (one cell is 6x the whole 5 GHz tank, 88.5 fF) | 1.7844 | n/a | **< 1** | no N >= 1 in 4.5-5.5 GHz | **ruled out**: row 5, row 1 |
| 7 | `mos_xlarge` (4 x `mos_large` in parallel); N = 1/side | 2079 / 1165 | 1.7844 | n/a | < 1 | none | ruled out: row 5, row 1 |
| 8 | lower fixed-C budget alone (design route), any cell | as above | unchanged: F does not enter `r_eff` | for `mos_small` the axis ends at F = 0 (row 1); for the larger cells F is not the binding row | | | **not a survivor on its own** |
| 9 | `mos_small` on a dispersionless L (the limit of the inductor axis) | | 1.3494 | const-L ceiling 1.162 at F = 0; row 2 needs F <= 0.062 V, i.e. 6.4 fF at V = 104 fF (N = 11/side), under the 7.3 fF floor | | | ruled out; and no validated geometry is dispersionless: `p11` is the flattest usable (L_diff +7.0 % from 4.5 to 5.0 GHz, +7.9 % over the 4.25-4.85 GHz span the small-cell banks occupy), `p13` steeper, `p1` (Q 6.46) fails row 5 |
| 10 | gates on the tank node, well on `Vctrl` (the other wiring) | | J leaves the tank node (r -> 1.88) but `V_GB` then sweeps the accumulation side | | | | **excluded per `design/README.md`** "Varactor polarity": "nearly no tuning". Not screened numerically: the record does not sweep `V_GB > 0` (missing quantity) |
| 11 | the junction as the tuning element (J 14.52 -> 8.41 fF over 0 -> 3.3 V reverse, 1.73x) | | | | | | unreachable: J varies only if the well voltage varies, i.e. the well is off the tank node, and then the junction is not on the tank |
| 12 | `dantenna` / `dpantenna` (the PDK's other tunable devices) | | 1.03-1.24 [M] | | device Q <= 1.7 at 1 GHz [M], so loaded Q < 1.7 | | ruled out: `sim/varactor-characterization/README.md` finding 2 |
| 13 | band switching (option (c)) | | | every band needs (F_i + V)/(F_i + V/r) >= 1.3225 for continuity; with r = 1.3494 and `p11` that is the same 1.123 ceiling | | | cannot lift a within-band shortfall; out of scope per DR-001 and Decision 4 |
| 14 | probe P1: 3.74/0.30/Nx 2; pj 14.36 um; J 9.29 fF, Q_J 15.5 [C] | | `Ccore_min` >= 8.81 fF (if `r_int` = 1.877) or >= 6.09 (if 2.078) gives `r_eff` >= 1.427 | | Q at 5 GHz >= ~10 needed at a ~75 % share | | **unqualified**: intrinsic C(V) and Q not in any record |
| 15 | probe P2: 3.74/0.30/Nx 3; pj 15.72 um; J 10.16 fF, Q_J 16.4 | | >= 9.65 / >= 6.66 fF | | | | unqualified: same gap |
| 16 | probe P3: 3.74/0.30/Nx 4; pj 17.08 um; J 11.04 fF, Q_J 16.6 | | >= 10.48 / >= 7.24 fF | | | | unqualified: same gap |
| 17 | probe P4: 6.00/0.30/Nx 1; pj 17.52 um; J 11.33 fF, Q_J 10.0 | | >= 10.75 / >= 7.43 fF | | | | unqualified: same gap |
| 18 | probe P5: 3.74/0.55/Nx 1; pj 13.50 um; J 8.73 fF, Q_J 13.0 | | >= 8.28 / >= 5.72 fF | | | | unqualified: same gap |

Reading of the table:

- **Rows 1-3 (`mos_small`).** The cell misses the device ratio by 5.4 %
  (6.5 % at `ss`/27 C). It also fails row 2 on its own: with `p11`'s L(f)
  the best realised ratio of any bank centred in row 1, at any F from 0 to
  20 fF, is **1.123** (N = 14/side, F = 0, centre 4.55 GHz), because L_diff
  rises toward the 9.42 GHz SRF and pulls the high end down. Loaded Q is
  fine (7.0-7.5 by the rule; the committed bench reads 10.00 by its
  phase-bandwidth estimator for the 16-cell bank, so the rule is the
  conservative side). This is the same structural finding
  `design/README.md` "Re-tune against the corrected netlist (#93)" states,
  now with the F axis exhausted.
- **Rows 4-7 (the larger cells).** The device ratio is not their problem:
  with the card's J, `mos_mid` maps to 1.84, not the 1.427 the Context's
  transfer assumption gave. Row 5 is: a `mos_mid` bank needs a varactor
  share >= 53 % for row 2 and row 5 allows 19 % (loaded Q 2.3-3.0 at the
  row-1 banks); `mos_large`/`mos_xlarge` have Q 0.39 at 5 GHz, where the
  record's extracted ratio inverts (0.68), and one cell already exceeds the
  whole tank. No corner in the campaign flips a Q miss of 2x or 15x.
- **Rows 8-13 (the other named routes).** Reducing F, re-wiring, the PDK's
  other devices and band switching each fail on arithmetic or on committed
  measurement, as stated per row.
- **Rows 14-18 (the wider geometry set).** This is the one route committed
  evidence cannot close. `mos_small` misses the ratio figure of merit
  (`Ccore_min` / pj = 0.428 fF/um against 0.614 needed if `r_int` = 1.877,
  or 0.424 if `r_int` = 2.078) while `mos_mid` has it (2.26) and fails only
  Q. Whether a legal geometry has both is **not determined by any record**.

**Missing evidence, kept apart from demonstrated limits.**

| kind | item |
|---|---|
| demonstrated limit (committed evidence + arithmetic) | `mos_small`: `r_eff` 1.349 < 1.427 and realised ratio <= 1.123 in row 1 on `p11` at any F; `mos_mid`: row 5 at every share row 2 needs; `mos_large`/`mos_xlarge`: row 5 and row 1; the F axis for `mos_small` (rows 8-9); the junction as tuning element, the antenna diodes and band switching (rows 11-13) |
| missing evidence | the intrinsic C(V) and Q at 5 GHz of any geometry other than the four record points (probes P1-P5); the true parasitic F of a re-tuned layout (the 5.14 fF is the pre-#79 figure); the accumulation-side C(`V_GB` > 0) of the sg13_hv_svaricap, which is why row 10 is excluded on the committed reading of `design/README.md` rather than on a number |
| model limits of this screen | lumped LC, no HBT loading, cell scaling assumed outside the 4x `mos_large` evidence, small-signal (no large-signal junction modulation), L(f) from the EM fit validated over 0.3-8.008 GHz |

### Decision (amended; replaces the route of Decision 3 and the inventory of Decision 1)

1. **"None clears" routes to design work.** Decision 3's fallback, the
   option (a) row-2 supersession and its proposed X/Y text, is withdrawn.
   Row 2 stays binding as ratified: target f_max/f_min >= 1.15, stretch
   >= 1.20. Nothing in this record authorises X or Y; a different bound
   needs a new operator ruling with a requirement behind it.
2. **The four record geometries are ruled out** by the screen above, from
   committed evidence. #198 does **not** run its 270-corner campaign on
   them. Decision 1's clearing rule is unchanged and is what a campaign
   applies to whatever it measures.
3. **What qualifies a candidate for measurement.** All four, by arithmetic
   on committed inputs, before any corner is run: (i) worst `r_eff` over
   -40 and +27 C >= 1.427; (ii) with the bank's own V, eq. (1) leaves F_max
   at or above the fixed C the layout will carry, and the realised ratio on
   the intended inductor is >= 1.15; (iii) row 5's share at 5 GHz is at
   least the share (ii) needs; (iv) an integer bank reaches the row-1
   centre. The unqualified set is the geometries inside the legal box
   (w 3.74-9.74 um, l 0.3-0.8 um, Nx 1-10) that no record measures, with
   `Ccore_min` / pj >= 0.424-0.614 fF/um and a 5 GHz Q near the small
   cell's; probes P1-P5 are the screen's named examples, not a ratified
   inventory.
4. **Outcome of a campaign on a qualified candidate.** A complete, valid
   coverage of the required corners that clears identifies the cell for a
   separate design retune under the existing rows (Decision 2). A measured
   miss returns to design work under the binding row 2. Missing evidence
   leaves the result open. An empty qualified set after that is a
   demonstrated physical limit of the shipped varactor model and goes back
   to the operator as a written finding; it is still not a relax.
5. **Row-2 condition cell, sweep-coordinate wording.** Resolved by editing
   the cell in the same PR as this amendment: "varactor `V` at Vctrl=0"
   reads "varactor `V` at its `Cmax` end (DR-003 writes that end as
   Vctrl=0, the characterization sweep's coordinate; in oscillator
   coordinates it is Vctrl = 3.3 V)". The mapping is the one under
   "Notation" above: the sweep's `vctrl_v = 3.3 - Vctrl`, so `vctrl_v` = 0
   (`Cmax`, `V_GB` = 0) is oscillator Vctrl = 3.3 V. No number changes; the
   row-2 grader constants read the min/max cells and are untouched. The
   pinned inventories and the item-8 characterization digest are
   regenerated with the guarded wrapper (`.github/scripts/regen-signoff.sh`).
6. **#198.** Its hold stays. The four-geometry inventory, the 1,080-device
   row count and the preflight expectation built on them are superseded
   and must not be run; its fallback sentence ("points back to DR-006
   fallback (a)") is replaced by items 1 and 4. Its next inventory is set
   by the operator's disposition on this amendment, from item 3.

### Alternatives considered (amendment)

- **Run the 270 corners on the four geometries as ratified.** Not chosen:
   every one is ruled out above from committed evidence. The run would
   confirm a measured miss (`mos_small`) and three Q misses that no corner
   flips, and could not produce a clearing cell.
- **Relax row 2 now** (the withdrawn Decision 3). The ruling forbids it;
   a bound placed just under a measured result would be a relax to pass.
- **Ratify the probe set P1-P5 as #198's inventory here.** Not chosen:
   which geometries to measure is design work, and the ruling sends design
  work to the operator's disposition. The probes are named so that
  disposition has a starting point.

### Consequences (amendment)

- **#198 stays parked on #534** and does not run its four-geometry campaign.
  Its handoff is recorded on the issue; the body edit (inventory, counts,
  preflight expectation, fallback) belongs to that issue's owner and
  follows the operator's disposition.
- **Row 2, its stretch and row 3's derived floor are unchanged.** #50, #53
  and #94 keep waiting for a final netlist, as the original Consequences
  state.
- **The design route has three axes and the screen fixes their status:**
  a wider geometry set (open: unqualified probes), a lower fixed-C budget
  (exhausted for `mos_small`, not binding for the larger cells), and
  another wiring, device or band switching (excluded on arithmetic or on
  committed measurement). An inductor flatter in L(f) than `p11` would
  move the realised ratio, but no validated geometry is flatter; that is
  inductor work outside this record.
- **Bad consequences.** The screen is arithmetic, not a measurement: the
  `mos_small` row-2 finding rests on a lumped L(f) model calibrated at one
  bench point (0.3 %), and the junction law on a card checked at one
  geometry (1.6 %). Every probe may fail Q between the small and mid
  points; the record's three points cannot say where Q falls. Until the
  operator disposes, the netlist's centre stays outside row 1.
- **Row-2 condition cell.** One wording change in `spec/target-spec.md`;
  the grader/spec agreement check and the signoff inventories are
  regenerated, and no verdict of record changes.
