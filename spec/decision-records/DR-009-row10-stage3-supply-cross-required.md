# DR-009: DR-004 stage 3 is required — the full 405-point supply cross supersedes row 10's 18-point reading

- **Status**: **proposed** -- not binding until merged through the same
  Judge + Champion/operator path DR-004 took. **Provenance of the choice:**
  the disposition below was **not** an operator ruling. It was a `--yolo`
  auto-selection of option (a) (issue #568, comment by rjwalters, "Auto-selected
  under `--yolo` (confidence 92%), not an operator ruling", round
  `20261209-r33`, `r33-q46`). It is **reversible**: re-applying `loom:operator`
  to #568, or an operator reply, overrides it, and a later record would then
  supersede this one.
- **Date**: 2026-12-09
- **Decided by**: `--yolo` auto-selection (not an operator ruling); drafted by
  Builder agent, issue #568. Doc-only: this record decides what stage 3 must
  cover and does **not** run, enumerate or script it.
- **Supersedes**: **only DR-004's row-10 supply reading** (DR-004 "Decision",
  row 10, points 2-3: the 18-point stage-2 set as sufficient). Everything else
  in DR-004 -- the row 0, 3 and 7 dispositions and the stage-1 grid -- stands
  untouched. DR-004 is not edited (append-only rule); this record is the
  pointer to it.

## Context

DR-004 ratified a cheap reading of row 10: stage 1 (135 model-grid points at
3.300 V) plus stage 2 (18 supply sub-corners, `{2.970, 3.630} V` x
`{SLOW, TYP, FAST}` x `{-40, +27, +125} degC`). It made that reading
falsifiable: *if stage 2 moves any row's margin, at any of the 18 points, by
more than the margin stage 1 left on that row, the full 3-way cross (135 x 3 =
405 model-grid points) becomes required, and this reading of row 10 is
superseded by a record that says so.*

Stage 2 was run on the batch fleet under issue #50 and graded with DR-004's own
rule (`s2_status` in `sim/oscillator-core/supply_stage2.sh`, through
`report_supply_stage2_fleet.sh`). The falsifier fired. Evidence, from
`sim/oscillator-core/records/20261206-204103-682295e6-pvt-grid-closeout.md`
(section "DR-004 stage 2: the falsifier fired") and
`...-pvt-grid-closeout-supply-stage2.csv`, re-counted from the CSV on
2026-12-09: **98 (row, point) comparisons -- 17 `ESCALATION_REQUIRED`, 45
`NO_ESCALATION`, 36 `INSUFFICIENT`** (row 4 and row-7 BVCEO compliance are not
carried by the fleet path, so from these inputs alone the report could never
have read all-clear). The closeout prose quotes "17 of the 62 comparisons this
path carries"; 62 = 17 + 45 are the decisive ones, 98 includes the 36
`INSUFFICIENT`. The 17 by row:

| Row | Escalating points | Stage 1 (3.300 V) -> stage 2 (CSV) |
|---|---|---|
| 1 (band 4.5-5.5 GHz) | all 9 at 2.970 V | margin -0.674 ... -0.725 GHz -> -0.769 ... -0.810 GHz; adverse, on a row stage 1 left no margin on |
| 7 swing (>= 0.40 V in `W`) | SLOW / TYP / FAST at 2.970 V, 125 degC | **MET -> NOT MET**: `Vpp_diff,min` 0.4517 / 0.4578 / 0.4608 V -> **0.3683 / 0.3735 / 0.3759 V** vs the 0.40 V floor |
| 7 swing | SLOW / TYP / FAST at 3.630 V, 125 degC | 0.4517 / 0.4578 / 0.4608 V -> 0.5445 / 0.5527 / 0.5576 V: a *favourable* move (+0.09 V) larger than the 0.052 ... 0.061 V stage 1 left; counted because DR-004 reads "moves" literally |
| 6 (startup margin >= 3.0) | FAST at 125 degC, both rails | bracket lower end 2.668 -> 1.833 (2.970 V, one ladder rung down); 2.668 -> 2.662 (3.630 V, adverse by 0.0067 on a row with no margin) |

Row 8 does not escalate (8.70 ... 9.23 mW of the 10 mW budget left at every
point), and no row-7 comparison at 27 or -40 degC escalates.

**The row-7 miss at 2.970 V / 125 degC stands on its own.** `Vpp_diff,min` of
0.3683-0.3759 V against 0.40 V is a miss at three measured points; it is
recorded as one by the #50 closeout and needs no stage 3 to be a miss. What
stage 3 settles is whether *other* process/rail combinations also miss it, and
by how much.

No bound in `spec/target-spec.md` is edited or relaxed by this record.

## Decision

1. **Stage 3 is required.** The full MOS `{tt,ss,ff,sf,fs}` x MIM
   `{cap_typ,cap_bcs,cap_wcs}` x HBT `{hbt_typ,hbt_bcs,hbt_wcs}` x T
   `{-40,+27,+125}` degC grid (the 135-point stage-1 grid) crossed with the
   three rails `{2.970, 3.300, 3.630} V` = **405 model-grid points**, as
   DR-004 conditioned. This follows DR-004's ratified escalation response
   exactly, with no narrowing.
2. **DR-004's 18-point reading of row 10 is superseded** and is no longer
   sufficient for rows 1, 6 and 7. Stage 2's 18 points remain valid evidence
   as the subset they are; they are not discarded and not re-run.
3. **This record runs nothing.** The run is a separate fleet task (follow-up
   issue linked from #568). It must go to the Spot batch fleet through `klt
   sim` with `--wait-for-capacity 600`; it is not hand-launched on a worker.
   The cost estimate DR-004 quoted (~+360 CPU-h on the local-bench model) is
   an upper frame; on the fleet the 180-unit stage-2 sweep took 796 s of engine
   time, so the fleet figure is expected to be far smaller (not measured for
   405 points).
4. **Rows to be reported by stage 3:** the same set stage 2 reported -- 1, 6,
   7 and 8 -- plus row 4 only via its own bench (see below).
5. **No bound moves.** Row 7's floor stays 0.40 V; row 1's band stays
   4.5-5.5 GHz. If stage 3 confirms the misses, any response (re-sizing,
   re-scoping a row) is a separate, later decision record, not made here.

## Alternatives considered

- **(b) A narrower stage-3 grid** (e.g. rails crossed only with the three
  125 degC vertices and the 2.970 V rail). Not chosen: it concentrates fleet
  time on the points stage 2 implicated, but the record would have to
  enumerate them and argue the residual risk at every omitted mixed-process
  combination (sf / fs MOS, mixed MIM/HBT) at both supply extremes, and stage
  2 only sampled aggregate vertices. DR-004's falsifier names the full cross.
- **(c) Retain the 18 stage-2 points** with a written argument that they
  suffice. Not chosen: it requires accepting an unknown extent of the row-7
  miss after the falsifier fired on three rows, which DR-004 explicitly
  declined to leave to argument.

## Consequences

- **Cost:** the largest fleet job in this repo to date. Batch capacity is
  vCPU-budgeted, so the submit must wait for capacity (`--wait-for-capacity
  600`); a `batch_no_capacity` is transient, not a reason to fall back to a
  local grid.
- **Not discharged by stage 3** (each remains owed on its own route):
  - **Row 4 (phase noise)** at the supply sub-corners is the `sim/phase-noise`
    stage-2 bench (#53's route), not the oscillator-core path.
  - **Row 7 BVCEO compliance** needs the cycle minimum of `V(TAIL)`, which the
    fleet corner report does not carry; stage 3 on this path cannot close it.
  - **Row 6 brackets** are one ladder rung wide (x3 ... x4 around the bound);
    the 125 degC "lower end drops a rung" moves are at the ladder's resolution
    and are not measured finer by repeating them at more corners.
- **Provenance risk:** because the choice is an auto-selection, an operator
  may reverse it. If reversed to (b) or (c), a successor record supersedes this
  one, and any stage-3 results already produced remain valid append-only
  evidence.
- **Hash pins:** this record is a new file under `spec/decision-records/`;
  DR-004 and `spec/target-spec.md` are unchanged, so no signoff regen is
  triggered by editing them.
- **Follow-up:** the fleet run is tracked by a separate `loom:triage` issue,
  linked below.

Follow-up run issue: #595.
