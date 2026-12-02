# Work Plan

This snapshot groups work by GitHub labels. Curated issues may still be
blocked or require an operator decision; curation does not approve dispatch.
See each issue for its current dependencies. The generated region changes
only when label state changes and the Guide debounce window has elapsed.

<!-- guide:plan-body:start -->
_Generated: 2026-12-02T23:42:05Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#465**: DR-006: ratify option (b) at r_eff >= 1.427 (#198) *(held: champion ratification hold)*
- **#478**: docs: cite design/README.md by section heading in DR-004 and DR-006 *(held: champion ratification hold)*
- **#491**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#50**: sim: run the oscillator-core graded row-10/11 PVT grid (~180 CPU-hours) and record the row 1/2/3/6/8 verdicts *(held)*
- **#53**: sim: run the graded row-10/11 phase-noise grid for design/vco.sch (spec row 4) and widen the ISF impulse spacing *(held)*
- **#62**: layout: LVS closure + signoff manifest refresh for sg13g2-vco (T1 item 1/2, part 3/3) *(held)*
- **#162**: lvs: runset strict top-port check logs 3 port-name findings ('LA,VDD' vs 'VDD') after the cross-reference matches *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#477**: DR-006's design/README.md line citations are all ~46-50 lines stale
- **#509**: Share the tank and stub A/B runner flow while preserving per-client batch flags

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#465**: DR-006: ratify option (b) at r_eff >= 1.427 (#198) *(held: champion ratification hold)*
- **#478**: docs: cite design/README.md by section heading in DR-004 and DR-006 — closes #477 *(held: champion ratification hold)*
- **#491**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*
- **#513**: refactor: extract shared A/B runner helper preserving per-client batch flags — closes #509

## Proposed

Issues carrying `loom:curated`.

- **#3**: Gap to T1 sim-validated: artifact-presence checklist (bootstrap tracker) *(curated)* *(held)*
- **#50**: sim: run the oscillator-core graded row-10/11 PVT grid (~180 CPU-hours) and record the row 1/2/3/6/8 verdicts *(curated)* *(held)*
- **#53**: sim: run the graded row-10/11 phase-noise grid for design/vco.sch (spec row 4) and widen the ISF impulse spacing *(curated)* *(held)*
- **#59**: layout: draw and commit sg13g2-vco GDS/OASIS (T1 item 1/2, analog full-custom) — unblocked now that #57/DR-004 landed *(curated)* *(held)*
- **#62**: layout: LVS closure + signoff manifest refresh for sg13g2-vco (T1 item 1/2, part 3/3) *(curated)* *(held)*
- **#144**: Auditor Capability Request: simulator-free validation tools missing on audit host *(curated)* *(held)*
- **#260**: T1 item 7 (post-layout verification): klt pex of layout/vco.gds against the ratified oscillator rows *(curated)* *(held)*
- **#457**: Retire the klt 0.6.0 fleet-client default in run_tank_ab.sh *(curated)* *(held)*
- **#477**: DR-006's design/README.md line citations are all ~46-50 lines stale *(curated)*
- **#509**: Share the tank and stub A/B runner flow while preserving per-client batch flags *(curated)*
- **#515**: Run the archived nominal substrate-tank request on a batch submit worker *(curated)*

## Proposed (Architect / Hermit)

- **#198**: sim: bounded bn=substrate varactor cell characterization per DR-006 option (b) (gated on ratification) *(architect)* *(held)*
- **#514**: Extract duplicated signoff payload and T1-direction Python heredocs out of check-signoff.sh and regen-signoff.sh *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 3 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 7 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 4 |
| Curated | 11 |
| Architect / Hermit proposals | 2 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
