#!/usr/bin/env bash
# DR-004 stage-2 escalation REPORT for the fleet path (issue #50): the same
# rule as report_supply_stage2.sh -- s2_status in supply_stage2.sh is the ONE
# implementation of "stage 2 moved the margin by more than stage 1 left" --
# applied to the CSVs grade_fleet_grid.py and grade_margin_fleet.sh wrote,
# instead of the local bench's record layout that script reads.
#
#   sim/oscillator-core/report_supply_stage2_fleet.sh STAGE1_GRADED.csv STAGE1_MARGIN_SUMMARY.csv \
#       STAGE2_GRADED.csv STAGE2_MARGIN_SUMMARY.csv OUT.csv
# With --stage3 before the five paths, the two off-nominal inputs cover
# both rails in full, including the stage-2 vertices. Compare 270 tuning
# curves and 66 ladders against the matching nominal measurements.
#
# PDK-FREE and simulator-free. For each of the 18 sub-corners supply_stage2.sh
# enumerates (and, for row 6, its 8 margin corners) it compares the stage-2
# margin with the margin the MATCHING nominal-rail stage-1 point left, in the
# row's own unit, positive = inside the bound:
#
#   row 1          min(f_min - 4.5 GHz, 5.5 GHz - f_max) over the COMPLETE Vctrl curve (GHz)
#   row 6          lower bound of the tail-current-scaling bracket - 3.0, the conservative end on
#                  both sides (the 8 margin corners only)
#   row 7 swing    min complete-window Vpp_diff - 0.40 V (V)
#   row 8          10 mW - large-signal core power at the band-centre Vctrl (mW)
#   row 4, row 7 compliance   INSUFFICIENT: neither is carried by this path (row 4 is the
#                  phase-noise ISF bench, issue #53; the fleet report has no cycle minimum of
#                  V(TAIL)). The OVERALL line therefore reads ESCALATION_REQUIRED if any compared
#                  (row, point) escalates, and INSUFFICIENT_EVIDENCE otherwise: from these inputs
#                  alone it can never read NO_ESCALATION.
#
# The bounds are osc_bench.sh's own (OSC_ROW*), read, never restated. Status
# tokens are s2_status's own. A present but incomplete curve or a ladder with
# an unavailable bracket yields INSUFFICIENT. A lookup that does not find
# exactly one matching row fails the whole report, leaving no partial output.
# Escalation routes to a superseding decision record (DR-004 stage 3).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
stage=2
if [[ ${1:-} == --stage3 ]]; then stage=3; shift; fi
[[ $# -eq 5 ]] || { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' >&2; exit 2; }
G1="$1" M1="$2" G2="$3" M2="$4" OUT="$5"
[[ -e "${OUT}" ]] && { echo "error: ${OUT} already exists; sim/ evidence is append-only." >&2; exit 2; }
for f in "${G1}" "${M1}" "${G2}" "${M2}"; do [[ -f "$f" ]] || { echo "error: missing ${f}" >&2; exit 2; }; done

# shellcheck source=osc_bench.sh
source "${HERE}/osc_bench.sh"
# shellcheck source=supply_stage2.sh
source "${HERE}/supply_stage2.sh"
s2_check_enumeration || exit 2

NOM="$(awk -v v="${S2_NOMINAL_RAIL}" 'BEGIN { printf "%.3f", v }')"
F1_LO="$(awk -v hz="${OSC_ROW1_F_MIN_HZ}" 'BEGIN { printf "%g", hz / 1e9 }')"
F1_HI="$(awk -v hz="${OSC_ROW1_F_MAX_HZ}" 'BEGIN { printf "%g", hz / 1e9 }')"
P8_MW="$(awk -v w="${OSC_ROW8_P_MAX_W}" 'BEGIN { printf "%g", w * 1e3 }')"

if [[ ${stage} == 3 ]]; then
  points="${HERE}/klt-sim/supply-stage3/comparison_points.py"
  curves="$(python3 -I "${points}" tuning "${S2_RAILS}" "${S2_TEMPS}")"
  ladders="$(python3 -I "${points}" margin "${S2_RAILS}" "${S2_TEMPS}")"
else
  curves="$(s2_enumerate)"
  ladders="$(s2_enumerate_margin)"
fi

# g_get <graded> <corner> <temp> <rail> <columns> -- space-separated fields from one grade row
g_get() {
  awk -F, -v c="$2" -v t="$3" -v r="$4" -v cols="$5" '
    BEGIN { nf = split(cols, fields, " ") }
    NR > 1 && $1 == c && $2 == t && $20 == r {
      v = $(fields[1])
      for (i = 2; i <= nf; i++) v = v " " $(fields[i])
      n++
    }
    END { if (n != 1) exit 3; print v }' "$1"
}
# m_get <margin-summary> <mos> <cap> <hbt> <temp> <rail> -- one ladder's lower bound
m_get() {
  awk -F, -v mos="$2" -v cap="$3" -v hbt="$4" -v t="$5" -v r="$6" -v nom="${NOM}" '
    NR == 1 { hasrail = ($15 == "vsup_v"); next }
    $2 == mos && $3 == cap && $4 == hbt && ($5 + 0) == (t + 0) {
      if (hasrail) { if (sprintf("%.3f", $15) != sprintf("%.3f", r)) next }
      else if (sprintf("%.3f", r) != sprintf("%.3f", nom)) next
      n++; lo = $9; hi = $10; verdict = $11; rc = $13; me = $14
    }
    END {
      if (n != 1) exit 3
      if (lo == "nan" && hi == "nan" && verdict == "UNDETERMINED") { print "nan"; exit }
      if (rc != "rc=0" || me != "model_error=0") exit 3
      print lo
    }' "$1"
}
must() { # <what> <command...> -- fail the report, naming the lookup, instead of skipping a point
  local what="$1" v; shift
  v="$("$@")" || { echo "error: ${what}: not exactly one matching row (or the ladder did not run clean) in ${G1} ${G2} ${M1} ${M2}" >&2; exit 1; }
  echo "${v}"
}

emit() { # process rail temp row v1 m1 v2 m2 note
  local st
  st="$(s2_status "$6" "$8")"
  echo "$1,$2,$3,$4,$5,$6,$7,$8,${st},$9" >> "${tmp}"
  COUNT[${st}]=$(( ${COUNT[${st}]:-0} + 1 ))
}
row1_margin() {
  if [[ "$1" != True ]]; then echo nan; return; fi
  awk -v a="$2" -v b="$3" -v lo="${F1_LO}" -v hi="${F1_HI}" "${S2_AWK_FINITE}"'BEGIN {
    if (!s2_fin(a) || !s2_fin(b)) { print "nan"; exit }
    x = a - lo; y = hi - b; printf "%.6g", (x < y) ? x : y
  }'
}
minus() {
  awk -v a="$1" -v b="$2" "${S2_AWK_FINITE}"'BEGIN {
    if (!s2_fin(a) || !s2_fin(b)) { print "nan"; exit }
    printf "%.6g", a - b
  }'
}

declare -A COUNT=()
# The report is assembled beside its destination and moved into place only when
# every lookup succeeded: a failed one leaves no half report under a record name.
tmp="$(mktemp "$(dirname "${OUT}")/.supply-stage2.XXXXXX")"
trap 'rm -f "${tmp}"' EXIT
echo "process,rail_v,temp_c,row,stage1_value,stage1_margin,stage${stage}_value,stage${stage}_margin,status,note" > "${tmp}"
while read -r proc rail temp mos cap hbt; do
  c="${mos}_${cap#cap_}_${hbt#hbt_}"
  r="$(awk -v x="${rail}" 'BEGIN { printf "%.3f", x }')"
  # ---- row 1
  curve1="$(must "row1 stage-1 curve ${c} ${temp} ${NOM} V" g_get "${G1}" "${c}" "${temp}" "${NOM}" "4 5 6")"
  curve2="$(must "row1 stage-${stage} curve ${c} ${temp} ${r} V" g_get "${G2}" "${c}" "${temp}" "${r}" "4 5 6")"
  read -r full1 f1a f1b <<< "${curve1}"
  read -r full2 f2a f2b <<< "${curve2}"
  note="-"; [[ "${full1}" == True && "${full2}" == True ]] || note="incomplete Vctrl curve"
  emit "${proc}" "${rail}" "${temp}" row1 "f_min=${f1a};f_max=${f1b}GHz" "$(row1_margin "${full1}" "${f1a}" "${f1b}")" \
       "f_min=${f2a};f_max=${f2b}GHz" "$(row1_margin "${full2}" "${f2a}" "${f2b}")" "${note}"
  # ---- row 7 swing
  v1="$(must "row7 swing stage-1 ${c} ${temp} ${NOM} V" g_get "${G1}" "${c}" "${temp}" "${NOM}" 17)"
  s1="$(must "row7 swing verdict stage-1 ${c} ${temp}" g_get "${G1}" "${c}" "${temp}" "${NOM}" 18)"
  v2="$(must "row7 swing stage-${stage} ${c} ${temp} ${r} V" g_get "${G2}" "${c}" "${temp}" "${r}" 17)"
  s2="$(must "row7 swing verdict stage-${stage} ${c} ${temp} ${r} V" g_get "${G2}" "${c}" "${temp}" "${r}" 18)"
  note="-"; [[ "${s1}" != "${s2}" ]] && note="swing ${s1} -> ${s2}"
  emit "${proc}" "${rail}" "${temp}" row7_swing "vpp_min_in_W=${v1}V" "$(minus "${v1}" "${OSC_ROW7_VPP_MIN_V}")" \
       "vpp_min_in_W=${v2}V" "$(minus "${v2}" "${OSC_ROW7_VPP_MIN_V}")" "${note}"
  # ---- row 8
  p1="$(must "row8 stage-1 ${c} ${temp} ${NOM} V" g_get "${G1}" "${c}" "${temp}" "${NOM}" 24)"
  p2="$(must "row8 stage-${stage} ${c} ${temp} ${r} V" g_get "${G2}" "${c}" "${temp}" "${r}" 24)"
  emit "${proc}" "${rail}" "${temp}" row8 "p_core=${p1}mW" "$(minus "${P8_MW}" "${p1}")" \
       "p_core=${p2}mW" "$(minus "${P8_MW}" "${p2}")" "-"
  # ---- rows this path does not carry
  emit "${proc}" "${rail}" "${temp}" row4 - nan - nan "not on this path: phase-noise ISF bench (issue #53)"
  emit "${proc}" "${rail}" "${temp}" row7_compliance - nan - nan "not on this path: no cycle minimum of V(TAIL)"
done <<< "${curves}"

while read -r proc rail temp mos cap hbt; do
  r="$(awk -v x="${rail}" 'BEGIN { printf "%.3f", x }')"
  lo1="$(must "row6 stage-1 ${proc} ${temp}" m_get "${M1}" "${mos}" "${cap}" "${hbt}" "${temp}" "${NOM}")"
  lo2="$(must "row6 stage-${stage} ${proc} ${temp} ${r} V" m_get "${M2}" "${mos}" "${cap}" "${hbt}" "${temp}" "${r}")"
  emit "${proc}" "${rail}" "${temp}" row6 "margin_lo=${lo1}" "$(minus "${lo1}" "${OSC_ROW6_MARGIN}")" \
       "margin_lo=${lo2}" "$(minus "${lo2}" "${OSC_ROW6_MARGIN}")" "lower end of the bracket on both sides"
done <<< "${ladders}"

esc=${COUNT[ESCALATION_REQUIRED]:-0}; ins=${COUNT[INSUFFICIENT]:-0}; no=${COUNT[NO_ESCALATION]:-0}
if (( esc > 0 )); then overall=ESCALATION_REQUIRED
elif (( ins > 0 )); then overall=INSUFFICIENT_EVIDENCE
else overall=NO_ESCALATION; fi
mv "${tmp}" "${OUT}"
trap - EXIT
echo "OVERALL ${overall}: ESCALATION_REQUIRED=${esc} NO_ESCALATION=${no} INSUFFICIENT=${ins} (row 4 and row 7 compliance are not carried by the fleet path)"
