# The card-shift probe (issue #628)

Stage 3 measures every point on the sanctioned varactor overlay (`vj = 0.3357`, no `tnom`). Stage 1 and stage 2
measured the same design on two older cards, and the DR-004 escalation report compares a stage-3 margin with the
stage-1 margin at the matching nominal-rail point. This probe measures what the card alone moves, by running the same
few points with both.

| | −40 °C | 27 °C | 125 °C |
|---|---|---|---|
| stage 1, stage 2 (measured) | PDK stock card, `vj = 0.1`, read from `$PDK_ROOT` through `sg13_hv_svaricap` | the same | `svar_rd125.spice`: `tnom = 125`, `vj = 0.1` |
| stage 3 (this card) | `svar_overlay.spice`: `vj = 0.3357`, no `tnom` | the same | the same |

## Method

- **Points.** The three stage-2 aggregate vertices (SLOW, TYP, FAST) × both off-nominal rails (2.970, 3.630 V) ×
  {−40, 27, 125} °C × `Vctrl` {0.0, 1.65, 3.3} V (both band ends and the band centre: row 1's `f_min`/`f_max` points
  and row 8's power point) × the two cards: 3 × 2 × 3 × 3 × 2 = **108 units**, all `pass`.
- **Decks.** Committed files, verbatim. The older cards are stage 2's own bodies
  (`../supply-stage2-post79/vco_core_body_rail<R>.spice` at −40/27 °C, `…_rd125.spice` at 125 °C); these are the bytes
  `supply-stage3/` carried before #628. The overlay is stage 3's `vco_core_body_rail<R>.spice` with
  `../svar_overlay.spice`. Each body is prefixed with its vertex's three `.lib` lines because klt 0.9.2's local
  backend does not expand `corners.process[]`; that is how the fleet runner composes a corner deck too.
- **Estimator.** The stage-3 request's own: `tran 1p 10n 0 2p`, the ngspice-46 operating point as `.nodeset`, the
  seven `.meas` cards, reduced as `grade_fleet_grid.py` reduces them: `f = 10 / t_10_periods`,
  `Vpp = vdiff_max − vdiff_min` over 5–10 ns, `P_core = |isup_avg| × rail`.
- **Engine.** ngspice 47, binary sha256 `39ca1adb826660324c3626f72bd946ec40704f0f3fc8e243c623f76e24b3eee2`, the
  fleet's own build (the stage-2 reports record the same digest); klt 0.9.2; IHP-Open-PDK v0.3.0 from `$PDK_ROOT`
  (`cornerHBT.lib`, `cornerMOShv.lib`, `cornerCAP.lib` at the digests the stage-2 reports record). The same engine,
  PDK and estimator ran both cards. The runs were local (`--backend local-parallel`, two single-threaded workers,
  `options.threads_per_worker: 1`): 975 s of engine time in all, median 8.2 s per unit.
- **Known answer.** Every one of the 54 older-card units was also measured on the fleet by stage 2
  (`../supply-stage2-post79/evidence/*/report.json`). `reduce_probe.py` compares the seven measurements of each:
  the largest relative difference is **0** (`known-answer.csv`). The local engine reproduces the fleet's numbers, so
  the shift measured here is the shift between the fleet's stage-1/2 numbers and stage 3's.

Reproduce: `gen_probe.py --pdk-root <PDK_ROOT>` writes the bodies and requests; `run_probe.sh` runs them and keeps
`reports/` (every report; the corner deck and log of eight units); `reduce_probe.py reports` writes `units.csv`,
`shift.csv` and `known-answer.csv`.

## Result (`shift.csv`, overlay − older card, over the three vertices and three `Vctrl` points)

| Temperature, rail | Δf | Δf / f | ΔVpp | ΔI_supply | ΔP_core |
|---|---|---|---|---|---|
| −40 °C, both rails | 0.000 MHz | 0 | −0.015 … 0.000 mV | 0.000 % | 0.0000 mW |
| 27 °C, both rails | 0.000 MHz | 0 | 0.000 … 0.005 mV | 0.000 % | 0.0000 mW |
| 125 °C, 2.970 V | +35.6 … +51.4 MHz | +0.96 … +1.23 % | +11.8 … +18.0 mV | 0.000 … 0.011 % | 0.0000 … 0.0001 mW |
| 125 °C, 3.630 V | +42.5 … +53.1 MHz | +1.09 … +1.26 % | +18.2 … +23.3 mV | −0.007 … 0.022 % | −0.0001 … 0.0003 mW |

- **At −40 °C and 27 °C the two cards do not move this bench**: no printed digit of frequency or supply current
  differs at 36 points, and swing differs by at most 0.015 mV. A stage-3 number at those temperatures compares with
  its stage-1 or stage-2 counterpart like for like.
- **At 125 °C the overlay reads higher than the ruled card**: frequency by 48–53 MHz (1.18–1.26 %) at `Vctrl` = 0 and
  1.65 V and by 36–43 MHz (0.96–1.10 %) at `Vctrl` = 3.3 V, and swing by 12–23 mV. Supply current and core power do
  not move.
  On the row-7 swing at 2.970 V, where stage 2's miss stands, the minimum over the probed `Vctrl` points (at 3.3 V)
  reads:

  | 2.970 V, 125 °C | SLOW | TYP | FAST |
  |---|---|---|---|
  | ruled card (stage 2, = DR-009's quoted minima) | 0.3683 V | 0.3735 V | 0.3759 V |
  | overlay | 0.3804 V | 0.3856 V | 0.3877 V |

  All three stay below the 0.40 V floor on the overlay card, by about 12 mV less.

**Limits.** Three vertices, three `Vctrl` points, two rails: the ranges above are what was measured, not bounds on
the other 42 process corners or the other seven `Vctrl` points, and the probe does not say which parameter of the
card carries the 125 °C shift (the two cards differ in `vj` and in the reference temperature the ruled card sets).
Only the tuning bench was probed: the row-6 margin ladder's bracket was not, and the nominal rail (3.300 V) was not.
One run per point; the known-answer comparison shows the engine is deterministic to the printed digits, so no
repeat variance was measured.

**How the escalation comparison handles this** is in [`../README.md`](../README.md).
