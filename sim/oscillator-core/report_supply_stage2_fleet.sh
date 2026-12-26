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
#   row 4          INSUFFICIENT: not carried by this path (the phase-noise ISF bench, issue #53)
#   row 7 compliance   INSUFFICIENT: there is no stage-to-stage comparison, because the nominal-rail
#                  stage-1 reports have no cycle minimum of V(TAIL). With --stage3 and an
#                  off-nominal graded CSV that carries it (issue #634), each point still shows its
#                  off-nominal verdict and margin, 2.2 V - VCE_max upper value (V), and the OVERALL
#                  line counts the verdicts. Points without the measurement (the stage-2 vertices)
#                  are NOT GRADED. The OVERALL line therefore reads ESCALATION_REQUIRED if any
#                  compared (row, point) escalates, and INSUFFICIENT_EVIDENCE otherwise: from these
#                  inputs alone it can never read NO_ESCALATION.
#
# The bounds are osc_bench.sh's own (OSC_ROW*), read, never restated. Status
# tokens are s2_status's own. A present but incomplete curve or a ladder with
# an unavailable bracket yields INSUFFICIENT. A missing or ambiguous grade
# column, or a lookup without exactly one matching row, fails the whole report.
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

# grade_columns <graded> <stage> -- tail flag and the ordered indices for g_get.
grade_columns() {
  awk -F, -v stage="$2" '
    NR == 1 {
      sub(/\r$/, "")
      for (i = 1; i <= NF; i++) { col[$i] = i; seen[$i]++ }
      names = "process temp_C vsup_v full_complete f_min_GHz f_max_GHz"
      names = names " row7_vpp_min_in_W_V row7_swing row8_p_core_mW"
      # The verdict header predates the two measured VCE columns (issue #634).
      tail = stage == 3 && ("row7_vce_max_V" in col || "row7_vce_max_upper_V" in col)
      if (tail) names = names " row7_bvceo_compliance row7_vce_max_upper_V"
      n = split(names, required, " ")
      for (i = 1; i <= n; i++) {
        name = required[i]
        if (seen[name] != 1) {
          printf "error: %s: %s grade column %s\n", FILENAME, (seen[name] ? "duplicate" : "missing"), name > "/dev/stderr"
          exit 1
        }
        indices = indices (i == 1 ? "" : ",") col[name]
      }
      print tail, indices
      exit
    }
    END {
      if (NR == 0) { printf "error: %s: missing grade header\n", FILENAME > "/dev/stderr"; exit 1 }
    }' "$1"
}
# g_get <graded> <corner> <temp> <rail> <indices> -- match on the first three
# columns in the validated list, then return the measurements in list order.
# Commas preserve empty fields and verdicts with spaces when the caller reads them.
g_get() {
  awk -F, -v c="$2" -v t="$3" -v r="$4" -v indices="$5" '
    BEGIN { count = split(indices, col, ",") }
    NR == 1 { next }
    { sub(/\r$/, "") }
    $col[1] == c && $col[2] == t && $col[3] == r {
      row = $col[4]
      for (i = 5; i <= count; i++) row = row "," $col[i]
      n++
    }
    END { if (n != 1) exit 3; print row }' "$1"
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

schema1="$(grade_columns "${G1}" 1)"
schema2="$(grade_columns "${G2}" "${stage}")"
read -r _ grade1_cols <<< "${schema1}"
read -r tail_graded grade2_cols <<< "${schema2}"
declare -A COUNT=() R7C=()
# The report is assembled beside its destination and moved into place only when
# every lookup succeeded: a failed one leaves no half report under a record name.
tmp="$(mktemp "$(dirname "${OUT}")/.supply-stage2.XXXXXX")"
trap 'rm -f "${tmp}"' EXIT
echo "process,rail_v,temp_c,row,stage1_value,stage1_margin,stage${stage}_value,stage${stage}_margin,status,note" > "${tmp}"
while read -r proc rail temp mos cap hbt; do
  c="${mos}_${cap#cap_}_${hbt#hbt_}"
  r="$(awk -v x="${rail}" 'BEGIN { printf "%.3f", x }')"
  grade1="$(must "row1 stage-1 curve ${c} ${temp} ${NOM} V" g_get "${G1}" "${c}" "${temp}" "${NOM}" "${grade1_cols}")"
  grade2="$(must "row1 stage-${stage} curve ${c} ${temp} ${r} V" g_get "${G2}" "${c}" "${temp}" "${r}" "${grade2_cols}")"
  IFS=, read -r full1 f1a f1b v1 s1 p1 <<< "${grade1}"
  IFS=, read -r full2 f2a f2b v2 s2 p2 verdict vup <<< "${grade2}"
  # ---- row 1
  note="-"; [[ "${full1}" == True && "${full2}" == True ]] || note="incomplete Vctrl curve"
  emit "${proc}" "${rail}" "${temp}" row1 "f_min=${f1a};f_max=${f1b}GHz" "$(row1_margin "${full1}" "${f1a}" "${f1b}")" \
       "f_min=${f2a};f_max=${f2b}GHz" "$(row1_margin "${full2}" "${f2a}" "${f2b}")" "${note}"
  # ---- row 7 swing
  note="-"; [[ "${s1}" != "${s2}" ]] && note="swing ${s1} -> ${s2}"
  emit "${proc}" "${rail}" "${temp}" row7_swing "vpp_min_in_W=${v1}V" "$(minus "${v1}" "${OSC_ROW7_VPP_MIN_V}")" \
       "vpp_min_in_W=${v2}V" "$(minus "${v2}" "${OSC_ROW7_VPP_MIN_V}")" "${note}"
  # ---- row 8
  emit "${proc}" "${rail}" "${temp}" row8 "p_core=${p1}mW" "$(minus "${P8_MW}" "${p1}")" \
       "p_core=${p2}mW" "$(minus "${P8_MW}" "${p2}")" "-"
  # ---- rows this path does not carry
  emit "${proc}" "${rail}" "${temp}" row4 - nan - nan "not on this path: phase-noise ISF bench (issue #53)"
  if (( tail_graded )); then
    R7C[${verdict}]=$(( ${R7C[${verdict}]:-0} + 1 ))
    value=-; [[ "${vup}" != nan ]] && value="vce_max_upper=${vup}V"
    emit "${proc}" "${rail}" "${temp}" row7_compliance - nan "${value}" "$(minus "${OSC_ROW7_BVCEO_MIN_V}" "${vup}")" \
         "off-nominal ${verdict}; no nominal-rail cycle minimum of V(TAIL) to compare"
  else
    emit "${proc}" "${rail}" "${temp}" row7_compliance - nan - nan "not on this path: no cycle minimum of V(TAIL)"
  fi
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
carried="row 4 and row 7 compliance are not carried by the fleet path"
if (( tail_graded )); then
  carried="row 4 is not carried by the fleet path; row 7 compliance has no stage-to-stage comparison, the nominal rail having no cycle minimum of V(TAIL); off-nominal curves: MET=${R7C[MET]:-0} NOT MET=${R7C[NOT MET]:-0} WITHIN SAMPLING BOUND=${R7C[WITHIN SAMPLING BOUND]:-0} INCOMPLETE=${R7C[INCOMPLETE]:-0} NOT GRADED=${R7C[NOT GRADED]:-0}"
fi
echo "OVERALL ${overall}: ESCALATION_REQUIRED=${esc} NO_ESCALATION=${no} INSUFFICIENT=${ins} (${carried})"
