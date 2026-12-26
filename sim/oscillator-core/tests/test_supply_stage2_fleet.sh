#!/usr/bin/env bash
# PDK-free known-answer check of report_supply_stage2_fleet.sh (issue #50): the
# DR-004 escalation rule on the CSVs grade_fleet_grid.py writes, built here from
# synthetic units through that same grader. Runs no simulator; needs bash, awk
# and python3.
#
# Covers: every one of the 18 sub-corners and 8 margin corners compared; the
# rule's three outcomes on each of rows 1, 6, 7 swing and 8 (adverse and
# favourable moves beyond a remaining margin, equality not escalating, a move on
# a row that had no margin); a verdict flip named in the note column; rows 4 and
# 7 compliance INSUFFICIENT on this path; the OVERALL line; a missing or
# duplicated stage-1 or stage-2 row failing the whole report instead of skipping
# a point; empty graded fields keeping their place; the append-only refusal. On
# --stage3: reordered grade CSVs with CRLF give the same report, the row 7
# compliance pair keeps an empty field and a verdict with spaces in place, and
# a missing or duplicated off-nominal curve fails the report. Missing or
# ambiguous grade columns fail before any report is published. The recorded
# stage-2 closeout report reproduces from its committed grades.
# Usage: tests/test_supply_stage2_fleet.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/.." && pwd)"
unset PDK_ROOT PDK SG13G2_NGSPICE_MODELS SG13G2_OSDI_DIR OPENVAF_OSDI OSDI_DIR
# shellcheck source=../supply_stage2.sh
source "${EXPERIMENT_DIR}/supply_stage2.sh"

W="$(mktemp -d)"; trap 'rm -rf "${W}"' EXIT
FAIL=0
check() { if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1 (got '$2', want '$3')"; FAIL=1; fi; }

# write_units <file> <rail> <f at Vctrl 0, GHz> <vdiff_pp, V> <p_core, mW>
# over every sub-corner of s2_enumerate at this rail (the nominal rail means all
# 18, i.e. stage 1): f = f0 - 0.20*V/3.3 GHz, so every curve lies below row 1's
# 4.5 GHz floor at both rails (a stage-1 margin that is negative to begin with),
# swing is flat in Vctrl, current is p/rail.
write_units() {
  local f0="$3" vpp="$4" pmw="$5" proc rail temp mos cap hbt c v f t
  echo "process,vct_V,temp_C,status,t_10_periods_s,f_osc_GHz_from_10_periods,vdiff_pp_V,diagnostic_codes,vsup_v,vcm_pp_V,isup_avg_A,vtail_avg_V,engine,window_ns,source" > "$1"
  while read -r proc rail temp mos cap hbt; do
    [[ "$2" == 3.300 || "${rail}" == "$2" ]] || continue
    rail="$2"
    c="${mos}_${cap#cap_}_${hbt#hbt_}"
    for v in 0.0 0.3 0.6 0.9 1.2 1.65 1.8 2.4 3.0 3.3; do
      read -r f t < <(awk -v v="${v}" -v f0="${f0}" 'BEGIN { f = f0 - 0.20 * v / 3.3; printf "%.6f %.6g", f, 10 / (f * 1e9) }')
      echo "${c},${v},${temp},pass,${t},${f},${vpp},,$(awk -v r="${rail}" 'BEGIN { printf "%.3f", r }'),0.001,-$(awk -v p="${pmw}" -v r="${rail}" 'BEGIN { printf "%.6g", p / (r * 1000) }'),2.5,47+nodeset,5-10,test" >> "$1"
    done
  done < <(s2_enumerate)
}

# Stage 1: band centre f0 4.20 GHz, swing 0.50 V (0.10 V of margin), 1.0 mW.
# Stage 2 at 2.970 V: lower frequency (adverse on a row with no margin), swing
# 0.35 V (MET -> NOT MET, a 0.15 V move), 0.9 mW.
# Stage 2 at 3.630 V: higher frequency (favourable on a row with no margin), swing
# 0.62 V (a favourable 0.12 V move, still beyond the 0.10 V margin), 1.1 mW.
write_units "${W}/u1.csv" 3.300 4.20 0.50 1.0
write_units "${W}/u2a.csv" 2.970 4.15 0.35 0.9
write_units "${W}/u2b.csv" 3.630 4.25 0.62 1.1
head -1 "${W}/u2a.csv" > "${W}/u2.csv"; tail -n +2 "${W}/u2a.csv" "${W}/u2b.csv" >> "${W}/u2.csv"
python3 -I "${EXPERIMENT_DIR}/grade_fleet_grid.py" "${W}/u1.csv" "${W}/g1.csv" > /dev/null
python3 -I "${EXPERIMENT_DIR}/grade_fleet_grid.py" "${W}/u2.csv" "${W}/g2.csv" > /dev/null

# Margin ladders: stage 1 leaves 0.5 (lower bound 3.5) at every margin corner.
# Stage 2 keeps it at 2.970 V (equality does not escalate) and all but one corner
# at 3.630 V (3.4: a 0.1 move inside the margin); SLOW at 3.630 V, at both its
# temperatures, drops to 2.9, a 0.6 move beyond the 0.5 left. Expected: 29
# ESCALATION_REQUIRED (9 row 1, 18 row 7 swing, 2 row 6), 33 NO_ESCALATION, 36
# INSUFFICIENT.
echo "corner,mos,cap,hbt,temp_c,itail_nominal_a,itail_last_osc_a,itail_first_fail_a,margin_lower_bound,margin_upper_bound,row6_verdict,row6_bound,ngspice_rc,model_error" > "${W}/m1.csv"
echo "corner,mos,cap,hbt,temp_c,itail_nominal_a,itail_last_osc_a,itail_first_fail_a,margin_lower_bound,margin_upper_bound,row6_verdict,row6_bound,ngspice_rc,model_error,vsup_v" > "${W}/m2.csv"
while read -r proc rail temp mos cap hbt; do
  # the nominal-rail ladder exists once per (vertex, temperature): both rails' rows name it
  if [[ "${rail}" == 2.970 ]]; then
    echo "s1_${proc}_${temp},${mos},${cap},${hbt},${temp},2e-04,5.7e-05,4.4e-05,3.5,5.5,MET,3.0,rc=0,model_error=0" >> "${W}/m1.csv"
  fi
  lo=3.4; [[ "${rail}" == 2.970 ]] && lo=3.5; [[ "${proc}" == SLOW && "${rail}" == 3.630 ]] && lo=2.9
  echo "s2_${proc}_${rail}_${temp},${mos},${cap},${hbt},${temp},2e-04,5.7e-05,4.4e-05,${lo},5.5,MET,3.0,rc=0,model_error=0,${rail}" >> "${W}/m2.csv"
done < <(s2_enumerate_margin)

"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1.csv" "${W}/m1.csv" "${W}/g2.csv" "${W}/m2.csv" "${W}/out.csv" > "${W}/out.txt" 2> "${W}/out.err"
check "exit 0 on a complete report" "$?" "0"
check "one line per (row, point)" "$(wc -l < "${W}/out.csv" | tr -d ' ')" "99"
check "nothing on stderr" "$(cat "${W}/out.err")" ""
check "OVERALL" "$(cat "${W}/out.txt")" "OVERALL ESCALATION_REQUIRED: ESCALATION_REQUIRED=29 NO_ESCALATION=33 INSUFFICIENT=36 (row 4 and row 7 compliance are not carried by the fleet path)"
check "status counts" "$(tail -n +2 "${W}/out.csv" | cut -d, -f9 | sort | uniq -c | tr -s ' ' | tr '\n' ';')" " 29 ESCALATION_REQUIRED; 36 INSUFFICIENT; 33 NO_ESCALATION;"
row() { awk -F, -v p="$1" -v r="$2" -v t="$3" -v f="$4" 'NR > 1 && $1 == p && $2 == r && $3 == t && $4 == f { print $0 }' "${W}/out.csv"; }
check "row 1 adverse on a row with no margin" "$(row TYP 2.970 -40 row1 | cut -d, -f6,8,9)" "-0.5,-0.55,ESCALATION_REQUIRED"
check "row 1 favourable on a row with no margin" "$(row TYP 3.630 -40 row1 | cut -d, -f6,8,9)" "-0.5,-0.45,NO_ESCALATION"
check "row 7 swing flip is named" "$(row SLOW 2.970 125 row7_swing | cut -d, -f6,8,9,10)" "0.1,-0.05,ESCALATION_REQUIRED,swing MET -> NOT MET"
check "row 7 favourable move beyond the margin" "$(row FAST 3.630 27 row7_swing | cut -d, -f6,8,9,10)" "0.1,0.22,ESCALATION_REQUIRED,-"
check "row 8 inside its margin" "$(row TYP 2.970 125 row8 | cut -d, -f5,6,7,9)" "p_core=1.0000mW,9,p_core=0.9000mW,NO_ESCALATION"
check "row 6 equality does not escalate" "$(row FAST 2.970 -40 row6 | cut -d, -f6,8,9)" "0.5,0.5,NO_ESCALATION"
check "row 6 move inside the margin" "$(row FAST 3.630 -40 row6 | cut -d, -f6,8,9)" "0.5,0.4,NO_ESCALATION"
check "row 6 move beyond the margin" "$(row SLOW 3.630 125 row6 | cut -d, -f6,8,9)" "0.5,-0.1,ESCALATION_REQUIRED"
check "row 4 is insufficient on this path" "$(row TYP 3.630 125 row4 | cut -d, -f6,8,9)" "nan,nan,INSUFFICIENT"
check "rows not on this path" "$(tail -n +2 "${W}/out.csv" | cut -d, -f4 | grep -c -x -e 'row4' -e 'row7_compliance')" "36"

# A missing stage-2 point fails the whole report rather than skipping it.
grep -v '^tt_typ_typ,125,.*2\.970' "${W}/g2.csv" > "${W}/g2-hole.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1.csv" "${W}/m1.csv" "${W}/g2-hole.csv" "${W}/m2.csv" "${W}/hole.csv" > /dev/null 2> "${W}/hole.err"
check "a missing point fails the report" "$?" "1"
check "no partial report left behind" "$(ls "${W}"/hole.csv "${W}"/.supply-stage2.* 2>/dev/null | wc -l | tr -d ' ')" "0"
check "the failed lookup is named" "$(grep -c 'error: row1 stage-2 curve tt_typ_typ 125 2.970 V: not exactly one matching row' "${W}/hole.err")" "1"
# A missing stage-1 point likewise.
grep -v '^ff_bcs_bcs,-40,' "${W}/g1.csv" > "${W}/g1-hole.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1-hole.csv" "${W}/m1.csv" "${W}/g2.csv" "${W}/m2.csv" "${W}/hole.csv" > /dev/null 2> "${W}/hole.err"
check "a missing baseline fails the report" "$?" "1"
check "the baseline lookup is named" "$(grep -c 'error: row1 stage-1 curve ff_bcs_bcs -40 3.300 V: not exactly one matching row' "${W}/hole.err")" "1"
# A duplicated grade row is as unusable as a missing one.
{ cat "${W}/g1.csv"; grep '^tt_typ_typ,125,' "${W}/g1.csv"; } > "${W}/g1-dup.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1-dup.csv" "${W}/m1.csv" "${W}/g2.csv" "${W}/m2.csv" "${W}/hole.csv" > /dev/null 2> "${W}/hole.err"
check "a duplicated point fails the report" "$?" "1"
check "no partial report left behind by a duplicate" "$(ls "${W}"/hole.csv "${W}"/.supply-stage2.* 2>/dev/null | wc -l | tr -d ' ')" "0"
check "the duplicated lookup is named" "$(grep -c 'error: row1 stage-1 curve tt_typ_typ 125 3.300 V: not exactly one matching row' "${W}/hole.err")" "1"
# A present curve with one missing voltage is insufficient on either side.
awk -F, '!($1 == "ff_bcs_bcs" && $2 == "3.3" && $3 == -40)' "${W}/u1.csv" > "${W}/u1-partial.csv"
awk -F, '!($1 == "ss_wcs_wcs" && $2 == "3.3" && $3 == 125 && $9 == 2.970)' "${W}/u2.csv" > "${W}/u2-partial.csv"
for stage in 1 2; do
  python3 -I "${EXPERIMENT_DIR}/grade_fleet_grid.py" "${W}/u${stage}-partial.csv" "${W}/g${stage}-partial.csv" > /dev/null
done
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1-partial.csv" "${W}/m1.csv" "${W}/g2-partial.csv" "${W}/m2.csv" "${W}/partial.csv" > /dev/null
check "partial curves still produce a report" "$?" "0"
check "one missing baseline sample makes both row 1 comparisons insufficient" "$(awk -F, '$1 == "FAST" && $3 == -40 && $4 == "row1" { print $6, $9 }' "${W}/partial.csv")" $'nan INSUFFICIENT\nnan INSUFFICIENT'
check "one missing stage-2 sample makes its row 1 comparison insufficient" "$(awk -F, '$1 == "SLOW" && $2 == 2.970 && $3 == 125 && $4 == "row1" { print $8, $9 }' "${W}/partial.csv")" "nan INSUFFICIENT"
check "a missing window sample makes the swing comparison insufficient" "$(awk -F, '$1 == "SLOW" && $2 == 2.970 && $3 == 125 && $4 == "row7_swing" { print $8, $9 }' "${W}/partial.csv")" "nan INSUFFICIENT"
# An empty graded field keeps its place: the fields after it are not shifted.
awk -F, -v OFS=, 'NR > 1 && $1 == "ff_bcs_bcs" && $2 == -40 { $17 = ""; $18 = "" } { print }' "${W}/g1.csv" > "${W}/g1-empty.csv"
awk -F, -v OFS=, 'NR > 1 && $1 == "ff_bcs_bcs" && $2 == -40 && $20 == 2.970 { $24 = "" } { print }' "${W}/g2.csv" > "${W}/g2-empty.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1-empty.csv" "${W}/m1.csv" "${W}/g2-empty.csv" "${W}/m2.csv" "${W}/empty.csv" > /dev/null
check "empty graded fields still produce a report" "$?" "0"
check "an empty swing value and verdict stay in their fields" "$(awk -F, '$1 == "FAST" && $2 == 2.970 && $3 == -40 && $4 == "row7_swing" { print $5, $6, $9, $10 }' "${W}/empty.csv")" "vpp_min_in_W=V nan INSUFFICIENT swing  -> NOT MET"
check "the field after an empty one is not shifted" "$(awk -F, '$1 == "FAST" && $2 == 2.970 && $3 == -40 && $4 == "row8" { print $5, $7, $9 }' "${W}/empty.csv")" "p_core=1.0000mW p_core=mW INSUFFICIENT"

# An unavailable bracket carries no margin, even if the engine exited cleanly.
sed 's/^s1_FAST_-40,ff,cap_bcs,hbt_bcs,-40,.*/s1_FAST_-40,ff,cap_bcs,hbt_bcs,-40,2e-04,nan,nan,nan,nan,UNDETERMINED,3.0,rc=0,model_error=0/' "${W}/m1.csv" > "${W}/m1-partial.csv"
sed 's/^s2_SLOW_3\.630_125,ss,cap_wcs,hbt_wcs,125,.*/s2_SLOW_3.630_125,ss,cap_wcs,hbt_wcs,125,nan,nan,nan,nan,nan,UNDETERMINED,3.0,rc=1,model_error=1,3.630/' "${W}/m2.csv" > "${W}/m2-partial.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1.csv" "${W}/m1-partial.csv" "${W}/g2.csv" "${W}/m2-partial.csv" "${W}/partial-margin.csv" > /dev/null
check "unavailable brackets still produce a report" "$?" "0"
check "a missing baseline bracket makes both row 6 comparisons insufficient" "$(awk -F, '$1 == "FAST" && $3 == -40 && $4 == "row6" { print $6, $9 }' "${W}/partial-margin.csv")" $'nan INSUFFICIENT\nnan INSUFFICIENT'
check "a missing stage-2 bracket makes its row 6 comparison insufficient" "$(awk -F, '$1 == "SLOW" && $2 == 3.630 && $3 == 125 && $4 == "row6" { print $8, $9 }' "${W}/partial-margin.csv")" "nan INSUFFICIENT"

# A ladder that did not run clean is not a margin.
sed '/^s2_FAST_2\.970_-40,/s/,rc=0,/,rc=1,/' "${W}/m2.csv" > "${W}/m2-rc.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1.csv" "${W}/m1.csv" "${W}/g2.csv" "${W}/m2-rc.csv" "${W}/hole.csv" > /dev/null 2> "${W}/hole.err"
check "an unclean ladder fails the report" "$?" "1"
check "the ladder lookup is named" "$(grep -c 'error: row6 stage-2 FAST -40 2.970 V: not exactly one matching row' "${W}/hole.err")" "1"
# Append-only.
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1.csv" "${W}/m1.csv" "${W}/g2.csv" "${W}/m2.csv" "${W}/out.csv" > /dev/null 2> "${W}/exists.err"
check "an existing report is refused" "$?" "2"

# Exercise the full stage-3 comparison with a known zero shift. Copy the
# nominal closeout grades to both rails in scratch; these are fixture values.
nom="${EXPERIMENT_DIR}/records/20261206-204103-682295e6-pvt-grid-closeout"
g1="${nom}-pvt-grid-graded.csv"
m1="${nom}-margin-summary.csv"
awk -F, -v OFS=, 'NR == 1 { print; next }
  { $20 = "2.970"; print; $20 = "3.630"; print }' "${g1}" > "${W}/all-curves.csv"
awk 'NR == 1 { print $0 ",vsup_v"; next }
  { print $0 ",2.970"; print $0 ",3.630" }' "${m1}" > "${W}/all-ladders.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" --stage3 "${g1}" "${m1}" \
  "${W}/all-curves.csv" "${W}/all-ladders.csv" "${W}/cross.csv" > "${W}/cross.out"
check "full stage-3 report" "$?" "0"
check "270 curves and 66 ladders with zero shift" \
  "$(cat "${W}/cross.out")" \
  "OVERALL INSUFFICIENT_EVIDENCE: ESCALATION_REQUIRED=0 NO_ESCALATION=876 INSUFFICIENT=540 (row 4 and row 7 compliance are not carried by the fleet path)"
check "one comparison per mixed-process point and row" \
  "$(awk -F, '$1 == "sf_bcs_wcs" && $2 == 2.970 && $3 == 125 { print $4 }' "${W}/cross.csv" | sort)" \
  $'row1\nrow4\nrow6\nrow7_compliance\nrow7_swing\nrow8'
# A duplicated nominal grade row fails the stage-3 report the same way (tt_typ_typ
# at -40 C is its first comparison, so the run stops at once).
{ cat "${g1}"; grep '^tt_typ_typ,-40,' "${g1}"; } > "${W}/g1-dup3.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" --stage3 "${W}/g1-dup3.csv" "${m1}" \
  "${W}/all-curves.csv" "${W}/all-ladders.csv" "${W}/cross-dup.csv" > /dev/null 2> "${W}/cross-dup.err"
check "a duplicated nominal point fails the stage-3 report" "$?" "1"
check "no partial stage-3 report left behind" "$(ls "${W}"/cross-dup.csv "${W}"/.supply-stage2.* 2>/dev/null | wc -l | tr -d ' ')" "0"
check "the duplicated stage-3 lookup is named" "$(grep -c 'error: row1 stage-1 curve tt_typ_typ -40 3.300 V: not exactly one matching row' "${W}/cross-dup.err")" "1"

# Stage 3 with the tail extrema (issue #634): the same known-answer units at both rails, a tail
# minimum added to every unit of every sub-corner curve but one (tt_typ_typ at -40 C, 2.970 V,
# as a stage-2 vertex arrives). Sub-corner units: Vpp 0.35 V at 2.970 V, 0.62 V at 3.630 V;
# tail 1.3..1.5 V, so VCE is 1.7575 V at 2.970 V and 2.485 V at 3.630 V. Every other curve of the
# cross is the nominal copy with no tail value, hence NOT GRADED.
awk -F, -v OFS=, 'NR == 1 { print $0, "vtail_min_V", "vtail_max_V"; next }
  $1 == "tt_typ_typ" && $3 == -40 && $9 == 2.970 { print $0, "", ""; next }
  { print $0, "1.3", "1.5" }' "${W}/u2.csv" > "${W}/u3.csv"
python3 -I "${EXPERIMENT_DIR}/grade_fleet_grid.py" "${W}/u3.csv" "${W}/g3.csv" > /dev/null
# every point the stage-3 report looks up: the synthetic sub-corner curves, and nominal copies for the rest
awk -F, 'FNR == 1 { if (NR == 1) print; next }
  NR == FNR { have[$1 FS $2 FS $20] = 1; print; next }
  !(($1 FS $2 FS $20) in have) { print $0 ",nan,nan" }' "${W}/g3.csv" "${W}/all-curves.csv" > "${W}/all-tail.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" --stage3 "${g1}" "${m1}" \
  "${W}/all-tail.csv" "${W}/all-ladders.csv" "${W}/tail.csv" > "${W}/tail.out"
check "stage-3 report with tail extrema" "$?" "0"
check "OVERALL counts the off-nominal verdicts" \
  "$(sed 's/.*(row 4/(row 4/' "${W}/tail.out")" \
  "(row 4 is not carried by the fleet path; row 7 compliance has no stage-to-stage comparison, the nominal rail having no cycle minimum of V(TAIL); off-nominal curves: MET=8 NOT MET=9 WITHIN SAMPLING BOUND=0 INCOMPLETE=0 NOT GRADED=253)"
rc() { awk -F, -v p="$1" -v r="$2" -v t="$3" '$1 == p && $2 == r && $3 == t && $4 == "row7_compliance" { print }' "${W}/tail.csv"; }
check "margin of a compliant point" "$(rc tt_typ_typ 2.970 27 | cut -d, -f5,6,9,10 ; rc tt_typ_typ 2.970 27 | awk -F, '{ print ($8 > 0.44 && $8 < 0.4426) }')" \
  $'-,nan,INSUFFICIENT,off-nominal MET; no nominal-rail cycle minimum of V(TAIL) to compare\n1'
check "margin of a point over the limit" "$(rc tt_typ_typ 3.630 27 | awk -F, '{ print ($8 < -0.285 && $8 > -0.287), $9, $10 }')" \
  "1 INSUFFICIENT off-nominal NOT MET; no nominal-rail cycle minimum of V(TAIL) to compare"
check "a vertex without the measurement" "$(rc tt_typ_typ 2.970 -40 | cut -d, -f7,8,10)" \
  "-,nan,off-nominal NOT GRADED; no nominal-rail cycle minimum of V(TAIL) to compare"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${W}/g1.csv" "${W}/m1.csv" "${W}/g3.csv" "${W}/m2.csv" "${W}/tail-s2.csv" > "${W}/tail-s2.out"
check "stage-2 report is unaffected by the tail columns" \
  "$(cat "${W}/tail-s2.out"; cmp -s "${W}/out.csv" "${W}/tail-s2.csv" && echo same)" "$(cat "${W}/out.txt")"$'\nsame'

# One lookup per curve (issue #643): rows 1, 7 swing, 8 and 7 compliance read the same grade row, each
# field by its column name. Reverse the columns and use CRLF, leaving a required field at the end of
# each line: a core grade in the nominal CSV and the compliance upper value in the off-nominal CSV.
reverse_crlf() {
  awk -F, -v last="$2" '
    NR == 1 { for (i = 1; i <= NF; i++) if ($i == last) final = i }
    { for (i = NF; i >= 1; i--) if (i != final) printf "%s,", $i; printf "%s\r\n", $final }' "$1"
}
reverse_crlf "${g1}" f_min_GHz > "${W}/g1-rev.csv"
reverse_crlf "${W}/all-tail.csv" row7_vce_max_upper_V > "${W}/all-tail-rev.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" --stage3 "${W}/g1-rev.csv" "${m1}" \
  "${W}/all-tail-rev.csv" "${W}/all-ladders.csv" "${W}/tail-rev.csv" > "${W}/tail-rev.out"
check "stage-3 report from reordered CRLF grade CSVs" "$?" "0"
check "reordered CRLF grade CSVs reproduce the report and OVERALL line" \
  "$(cmp -s "${W}/tail-rev.csv" "${W}/tail.csv" && cmp -s "${W}/tail-rev.out" "${W}/tail.out" && echo same)" "same"

check_bad_grade_header() {
  local label="$1" file="$2" problem="$3"
  local out="${W}/bad-report-${file##*/}"
  shift 3
  "${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "$@" "${out}" > "${W}/bad-header.out" 2> "${W}/bad-header.err"
  check "${label} exits 1" "$?" "1"
  check "${label} names the input and column" "$(cat "${W}/bad-header.err")" "error: ${file}: ${problem}"
  check "${label} leaves no report or OVERALL line" \
    "$(ls "${out}" "${W}"/.supply-stage2.* 2>/dev/null; cat "${W}/bad-header.out")" ""
}
# Change only the headers so each input still contains every curve. In particular, the
# stage-2 frequency column must fail validation before its values can shift the swing grade.
sed '1s/,vsup_v,/,supply_v,/' "${g1}" > "${W}/g1-bad-key.csv"
check_bad_grade_header "missing nominal key" "${W}/g1-bad-key.csv" "missing grade column vsup_v" \
  "${W}/g1-bad-key.csv" "${m1}" "${W}/g2.csv" "${W}/m2.csv"
sed '1s/,f_min_GHz,/,frequency_min_GHz,/' "${W}/g2.csv" > "${W}/g2-bad-freq.csv"
check_bad_grade_header "missing stage-2 frequency" "${W}/g2-bad-freq.csv" "missing grade column f_min_GHz" \
  "${g1}" "${m1}" "${W}/g2-bad-freq.csv" "${W}/m2.csv"
sed '1s/,f_max_GHz,/,f_min_GHz,/' "${W}/g2.csv" > "${W}/g2-dup-freq.csv"
check_bad_grade_header "duplicate stage-2 frequency" "${W}/g2-dup-freq.csv" "duplicate grade column f_min_GHz" \
  "${g1}" "${m1}" "${W}/g2-dup-freq.csv" "${W}/m2.csv"
for column in row7_bvceo_compliance row7_vce_max_upper_V; do
  sed "1s/${column}/renamed_${column}/" "${W}/all-tail.csv" > "${W}/tail-bad-${column}.csv"
  check_bad_grade_header "missing stage-3 ${column}" "${W}/tail-bad-${column}.csv" "missing grade column ${column}" \
    --stage3 "${g1}" "${m1}" "${W}/tail-bad-${column}.csv" "${W}/all-ladders.csv"
done

# The compliance pair keeps an empty upper value in its place and a verdict with two spaces whole. The
# graded CSV is edited directly: tt_typ_typ at 27 C and 2.970 V, MET, loses its upper value; at 125 C and
# 3.630 V its verdict and upper value are replaced, for a margin of -0.000154 V.
awk -F, -v OFS=, 'NR == 1 { for (i = 1; i <= NF; i++) col[$i] = i; print; next }
  $1 == "tt_typ_typ" && $2 == 27 && $20 == 2.970 { $col["row7_vce_max_upper_V"] = "" }
  $1 == "tt_typ_typ" && $2 == 125 && $20 == 3.630 { $col["row7_bvceo_compliance"] = "WITHIN SAMPLING BOUND"; $col["row7_vce_max_upper_V"] = "2.200154" }
  { print }' "${W}/all-tail.csv" > "${W}/all-tail-pair.csv"
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" --stage3 "${g1}" "${m1}" \
  "${W}/all-tail-pair.csv" "${W}/all-ladders.csv" "${W}/tail-pair.csv" > "${W}/tail-pair.out"
check "stage-3 report with an edited compliance pair" "$?" "0"
check "only the two edited points differ" "$(diff "${W}/tail.csv" "${W}/tail-pair.csv" | grep -c '^<')" "2"
pc() { awk -F, -v t="$1" -v r="$2" '$1 == "tt_typ_typ" && $2 == r && $3 == t && $4 == "row7_compliance" { print $7 "," $8 "," $10 }' "${W}/tail-pair.csv"; }
check "an empty upper value keeps its place" "$(pc 27 2.970)" \
  "vce_max_upper=V,nan,off-nominal MET; no nominal-rail cycle minimum of V(TAIL) to compare"
check "a verdict with two spaces stays whole" "$(pc 125 3.630)" \
  "vce_max_upper=2.200154V,-0.000154,off-nominal WITHIN SAMPLING BOUND; no nominal-rail cycle minimum of V(TAIL) to compare"
check "OVERALL counts the two-space verdict" \
  "$(sed 's/.*(row 4/(row 4/' "${W}/tail-pair.out")" \
  "(row 4 is not carried by the fleet path; row 7 compliance has no stage-to-stage comparison, the nominal rail having no cycle minimum of V(TAIL); off-nominal curves: MET=8 NOT MET=8 WITHIN SAMPLING BOUND=1 INCOMPLETE=0 NOT GRADED=253)"
# A missing or duplicated off-nominal curve fails the stage-3 report: exit 1, the curve named, no partial
# report. The first off-nominal curve, tt_typ_typ at -40 C and 2.970 V, is removed, then repeated.
first='($1 == "tt_typ_typ" && $2 == -40 && $20 == 2.970)'
awk -F, 'NR == 1 || !'"${first}" "${W}/all-tail.csv" > "${W}/all-tail-hole.csv"
{ cat "${W}/all-tail.csv"; awk -F, "${first}" "${W}/all-tail.csv"; } > "${W}/all-tail-dup.csv"
for case in hole dup; do
  what=missing; [[ "${case}" == dup ]] && what=duplicated
  "${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" --stage3 "${g1}" "${m1}" \
    "${W}/all-tail-${case}.csv" "${W}/all-ladders.csv" "${W}/tail-${case}.csv" > /dev/null 2> "${W}/tail-${case}.err"
  check "a ${what} off-nominal curve fails the stage-3 report" "$?" "1"
  check "no partial report left by the ${what} curve" "$(ls "${W}"/tail-${case}.csv "${W}"/.supply-stage2.* 2>/dev/null | wc -l | tr -d ' ')" "0"
  check "the ${what} off-nominal curve is named" \
    "$(grep -c 'error: row1 stage-3 curve tt_typ_typ -40 2.970 V: not exactly one matching row' "${W}/tail-${case}.err")" "1"
done
# The recorded stage-2 closeout (its committed 27-column grades) reproduces byte for byte.
"${EXPERIMENT_DIR}/report_supply_stage2_fleet.sh" "${g1}" "${m1}" "${nom}-stage2-graded.csv" \
  "${nom}-stage2-margin-summary.csv" "${W}/closeout.csv" > "${W}/closeout.out"
check "the recorded stage-2 closeout report reproduces" "$?" "0"
check "the recorded stage-2 closeout CSV is unchanged" "$(cmp -s "${W}/closeout.csv" "${nom}-supply-stage2.csv" && echo same)" "same"
check "the recorded stage-2 closeout OVERALL line" "$(cat "${W}/closeout.out")" \
  "OVERALL ESCALATION_REQUIRED: ESCALATION_REQUIRED=17 NO_ESCALATION=45 INSUFFICIENT=36 (row 4 and row 7 compliance are not carried by the fleet path)"
exit "${FAIL}"
