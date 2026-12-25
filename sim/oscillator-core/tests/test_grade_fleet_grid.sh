#!/usr/bin/env bash
# PDK-free known-answer check of grade_fleet_grid.py (issues #94, #50): synthetic
# per-unit CSV only. Prints one "PASS <name>" / "FAIL <name>" line per assertion.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
W="$(mktemp -d)"; trap 'rm -rf "${W}"' EXIT
FAIL=0
check() { if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1 (got '$2', want '$3')"; FAIL=1; fi; }
F="5.0000"   # the line below at band centre: 5.4 - 0.8*1.65/3.3 GHz = 5.0 GHz, as the grader prints it
{
  # Columns 8+ : an empty diagnostic, an EMPTY rail (-> nominal 3.3 V), no supply current at all.
  echo "process,vct_V,temp_C,status,t_10_periods_s,f_osc_GHz_from_10_periods,vdiff_pp_V,diagnostic_codes,vsup_v,isup_avg_A"
  # linear f = 5.4 - 0.8*V/3.3 GHz: ratio 5.4/4.6 = 1.1739; W span 0.4 GHz
  for v in 0.0 0.3 0.6 0.9 1.2 1.65 1.8 2.4 3.0 3.3; do
    f="$(awk -v v="$v" 'BEGIN { printf "%.6f", 5.4 - 0.8*v/3.3 }')"
    echo "full,${v},27,pass,1e-9,${f},0.5,,,"
  done
  # hole at 3.0 V -> INCOMPLETE
  for v in 0.0 0.3 0.6 0.9 1.2 1.65 1.8 2.4 3.3; do echo "hole,${v},27,pass,1e-9,5.0,0.5,,,"; done
  echo "hole,3.0,27,error,,,,measurement,,"
  # issue #50: row 8 at band centre, and the rail as part of a curve's identity.
  # pwr: 1 mA at every point -> 1 mA x 3.3 V = 3.3 mW at the nominal rail (target and stretch MET);
  #      the same process at the 2.970 V sub-corner rail -> 2.970 mW, a SEPARATE curve.
  # hot : band centre OUTSIDE row 1 (4.4 GHz) and 4 mA -> 13.2 mW (both NOT MET).
  # noc : supply current present everywhere but at band centre -> row 8 NOT AVAILABLE, never 0.
  # edge: ratio 1.1480 at ~4.0 GHz. The ten-period floor there is 100*2e-12*(4.0e9+4.6e9)/10
  #       = 0.172 %, so 1.1480 is inside the floor of 1.15: neither a pass nor a clean miss;
  #       1.20 stretch is clean NOT MET. (issue #50: a stage-2 point landed here.)
  # clean: ratio 1.1000 at the same frequencies, far below both bounds -> NOT MET.
  # low : a 4.45 GHz low edge under a 5.25 GHz high edge, 50 MHz under row 1's floor: OUTSIDE
  #       today. The section at the end moves the floor in a COPY of the bench and expects
  #       the verdict to follow (the bounds are read from osc_bench.sh, never restated).
  for v in 0.0 0.3 0.6 0.9 1.2 1.65 1.8 2.4 3.0 3.3; do
    f="$(awk -v v="$v" 'BEGIN { printf "%.6f", 5.4 - 0.8*v/3.3 }')"
    h="$(awk -v v="$v" 'BEGIN { printf "%.6f", 4.8 - 0.8*v/3.3 }')"
    e="$(awk -v v="$v" 'BEGIN { printf "%.6f", 4.6 - 0.6*v/3.3 }')"
    c="$(awk -v v="$v" 'BEGIN { printf "%.6f", 4.4 - 0.4*v/3.3 }')"
    l="$(awk -v v="$v" 'BEGIN { printf "%.6f", 5.25 - 0.8*v/3.3 }')"
    echo "low,${v},27,pass,1e-9,${l},0.5,,,"
    echo "edge,${v},27,pass,1e-9,${e},0.5,,3.300,-0.001"
    echo "clean,${v},27,pass,1e-9,${c},0.5,,3.300,-0.001"
    echo "pwr,${v},27,pass,1e-9,${f},0.5,,3.300,-0.001"
    echo "pwr,${v},27,pass,1e-9,${f},0.5,,2.970,-0.001"
    echo "hot,${v},125,pass,1e-9,${h},0.5,,3.300,-0.004"
    if [[ "${v}" == "1.65" ]]; then echo "noc,${v},27,pass,1e-9,${f},0.5,,3.300,"
    else echo "noc,${v},27,pass,1e-9,${f},0.5,,3.300,-0.001"; fi
  done
} > "${W}/u.csv"
python3 -I "${HERE}/../grade_fleet_grid.py" "${W}/u.csv" "${W}/g.csv" > "${W}/summary.txt"
col() { awk -F, -v p="$1" -v c="$2" 'NR>1 && $1==p { print $c }' "${W}/g.csv"; }
colr() { awk -F, -v p="$1" -v r="$2" -v c="$3" 'NR>1 && $1==p && $20==r { print $c }' "${W}/g.csv"; }
check "full row1"          "$(col full 7)"  "BOTH ENDPOINTS INSIDE"
check "full row2 ratio"    "$(col full 8)"  "1.17391"
check "full row2"          "$(col full 9)"  "MET"
check "full row2 stretch"  "$(col full 10)" "NOT MET"
check "full row3 coverage" "$(col full 13)" "0.5000"
check "full row3 kvco"     "$(col full 14)" "242.4"
check "full row3"          "$(col full 16)" "NOT MET"
check "full row7 swing"    "$(col full 18)" "MET"
check "full row7 bvceo"    "$(col full 19)" "NOT GRADED"
check "hole row2"          "$(col hole 9)"  "INCOMPLETE"
check "hole row3"          "$(col hole 16)" "INCOMPLETE"
# ---- appended columns (issue #50) -------------------------------------------------------------
check "empty rail is nominal"     "$(col full 20)" "3.300"
check "row1 at band centre"       "$(col full 21)" "${F}"
check "row1 at centre verdict"    "$(col full 22)" "MET"
check "row8 without current"      "$(col full 25)" "NOT AVAILABLE"
check "row8 stretch unavailable"  "$(col full 26)" "NOT AVAILABLE"
check "row8 power mW"             "$(colr pwr 3.300 24)" "3.3000"
check "row8 target"               "$(colr pwr 3.300 25)" "MET"
check "row8 stretch"              "$(colr pwr 3.300 26)" "MET"
check "rail identity kept"        "$(colr pwr 2.970 20)" "2.970"
check "row8 at sub-corner rail"   "$(colr pwr 2.970 24)" "2.9700"
check "two rails two curves"      "$(col pwr 2 | wc -l | tr -d ' ')" "2"
check "row1 low edge outside"     "$(col low 7)"  "AN ENDPOINT OUTSIDE"
check "row1 centre outside band"  "$(col hot 22)" "NOT MET"
check "row8 over target"          "$(col hot 25)" "NOT MET"
check "row8 over stretch"         "$(col hot 26)" "NOT MET"
check "row8 centre missing"       "$(col noc 24)" "nan"
check "row8 centre not available" "$(col noc 25)" "NOT AVAILABLE"
check "row2 inside the floor"    "$(col edge 9)"  "WITHIN QUANTIZATION FLOOR OF BOUND"
check "row2 stretch clean"       "$(col edge 10)" "NOT MET"
check "row2 floor pct"           "$(col edge 27)" "0.1720"
check "row2 far from bound"      "$(col clean 9)" "NOT MET"
check "summary nominal rail"     "$(grep -c 'rail=3.300 temp=27 row8: 3/3 corners <= 10 mW, worst 3.3000 mW' "${W}/summary.txt")" "1"
check "summary hot over target"   "$(grep -c 'rail=3.300 temp=125 row8: 0/1 corners <= 10 mW, worst 13.2000 mW' "${W}/summary.txt")" "1"
check "summary sub-corner rail"   "$(grep -c 'rail=2.970 temp=27 row8: 1/1 corners <= 10 mW, worst 2.9700 mW' "${W}/summary.txt")" "1"

# ---- the bounds are read from osc_bench.sh, never restated (issue #577) -------------------
# A bound moved in the bench reaches the verdict; a bound the bench no longer states as one
# plain literal stops the grader. Disposable copy of the tree (the grader, the helper it loads
# and the bench); every run is from an unrelated cwd, which is also what proves the bench is
# resolved relative to the grader rather than the working directory.
EXP="$(cd "${HERE}/.." && pwd)"
TREE="${W}/tree"; mkdir -p "${TREE}/sim/oscillator-core" "${TREE}/sim/tools" "${TREE}/cwd"
cp "${EXP}/grade_fleet_grid.py" "${EXP}/osc_bench.sh" "${TREE}/sim/oscillator-core/"
cp "${EXP}/../tools/bench_literal.py" "${TREE}/sim/tools/"
GT="${TREE}/sim/oscillator-core/grade_fleet_grid.py"; BT="${TREE}/sim/oscillator-core/osc_bench.sh"
rung() {  # rung <bench edit ("-" none)>: restore the bench copy, apply the edit, grade u.csv
  local edit="$1"
  cp "${EXP}/osc_bench.sh" "${BT}"; rm -f "${TREE}/g.csv"
  [[ "${edit}" == "-" ]] || sed -i -E "${edit}" "${BT}"
  (cd "${TREE}/cwd" && python3 -I "${GT}" "${W}/u.csv" "${TREE}/g.csv") > "${W}/tree.txt" 2>&1
}
tcol() { awk -F, -v p="$1" -v c="$2" 'NR>1 && $1==p { print $c }' "${TREE}/g.csv"; }
yn() { if "$@" >/dev/null 2>&1; then echo yes; else echo no; fi; }
rung -
check "unedited bench copy: low edge outside" "$(tcol low 7)" "AN ENDPOINT OUTSIDE"
# Row 1's floor lowered to 4.4 GHz in the bench copy (the gate, not this fixture, is what
# refuses a bench edit the spec does not carry): the 4.45 GHz low edge is now inside, and
# nothing else moved.
rung 's/^OSC_ROW1_F_MIN_HZ="[^"]*"/OSC_ROW1_F_MIN_HZ="4.4e9"/'
check "bench edit reaches the verdict"      "$(tcol low 7)"  "BOTH ENDPOINTS INSIDE"
check "bench edit leaves the ceiling"       "$(tcol full 7)" "BOTH ENDPOINTS INSIDE"
check "bench edit leaves row 2 alone"       "$(tcol full 9)" "MET"
# A bound the bench does not state as one plain literal: a nonzero exit, a diagnostic naming
# the constant and the bench, no traceback and no verdict file.
refused() {  # refused <label> <constant> <bench edit>
  local label="$1" var="$2" rc
  rung "$3"; rc=$?
  check "${label}: nonzero exit"        "$(yn test "${rc}" -ne 0)"                       "yes"
  check "${label}: names the constant"  "$(yn grep -q "${var}" "${W}/tree.txt")"         "yes"
  check "${label}: names the bench"     "$(yn grep -q 'osc_bench.sh' "${W}/tree.txt")"    "yes"
  check "${label}: no traceback"        "$(yn grep -q 'Traceback' "${W}/tree.txt")"       "no"
  check "${label}: no verdict file"     "$(yn test -e "${TREE}/g.csv")"                   "no"
}
refused "missing constant"      OSC_ROW1_F_MIN_HZ  '/^OSC_ROW1_F_MIN_HZ=/d'
# shellcheck disable=SC2016  # the ${R} must reach the bench copy unexpanded
refused "expansion, not literal" OSC_ROW2_RATIO     's/^OSC_ROW2_RATIO=.*/OSC_ROW2_RATIO="${R}"/'
refused "not a number"          OSC_ROW7_VPP_MIN_V 's/^OSC_ROW7_VPP_MIN_V=.*/OSC_ROW7_VPP_MIN_V="swing"/'

# ---- row 7 BVCEO compliance from the tail cycle minimum (issue #634) ----------------------------
# Flat 5 GHz, Vpp_diff 0.5 V, tail 1.3..1.5 V except where a curve says otherwise, rail 3.3 V:
#   VCE = 3.3 + 0.5/4 - 1.3 = 2.125 V
#   diff error = 0.5*2*sin^2(pi*5e9*2e-12/2) = 0.000246727 V; tail error = 0.1*2*sin^2(pi*1e10*2e-12/2) = 0.000197327 V
#   upper = 2.125 + 0.000246727/4 + 0.000197327 = 2.125259 V
# Every "bad point" sits at Vctrl 0.0, outside W: compliance covers the full axis.
# tmin 1.225 -> VCE 2.2000 is at the limit and its upper value is over it: WITHIN SAMPLING BOUND.
AXIS="0.0 0.3 0.6 0.9 1.2 1.65 1.8 2.4 3.0 3.3"
HEAD="process,vct_V,temp_C,status,t_10_periods_s,f_osc_GHz_from_10_periods,vdiff_pp_V,diagnostic_codes,vsup_v,isup_avg_A"
curve() {  # curve <name> <tmin at 0.0> <tmax at 0.0> [status at 0.0, or "skip"/"dup"]
  local v lo hi st
  for v in ${AXIS}; do
    lo=1.3; hi=1.5; st=pass
    if [[ "$v" == 0.0 ]]; then lo="$2"; hi="$3"; st="${4:-pass}"; fi
    if [[ "${st}" == skip ]]; then continue; fi
    if [[ "${st}" == error ]]; then echo "$1,${v},27,error,,,,measurement,3.300,,,"; continue; fi
    if [[ "${st}" == dup ]]; then st=pass; echo "$1,${v},27,pass,2e-9,5.0,0.5,,3.300,,${lo},${hi}"; fi
    echo "$1,${v},27,${st},2e-9,5.0,0.5,,3.300,,${lo},${hi}"
  done
}
{
  echo "${HEAD},vtail_min_V,vtail_max_V"
  curve ok 1.3 1.5
  curve over 1.2249 1.4249             # VCE 2.2001: just above the limit
  curve bound 1.2251 1.4251            # VCE 2.1999, upper 2.20016
  curve missing 1.3 1.5 skip
  curve errored 1.3 1.5 error
  curve blankmin "" 1.5
  curve blankmax 1.3 ""
  curve dup 1.3 1.5 dup
  curve overhole 1.0 1.2 | grep -v '^overhole,3.0,'    # over the limit on a partial curve: still NOT MET
  curve novalue "" "" | sed 's/,1\.3,1\.5$/,,/'        # a stage-2 vertex in a mixed merge: no tail value
} > "${W}/t.csv"
python3 -I "${HERE}/../grade_fleet_grid.py" "${W}/t.csv" "${W}/tg.csv" > "${W}/tsum.txt"
t() { awk -F, -v p="$1" -v c="$2" 'NR>1 && $1==p { print $c }' "${W}/tg.csv"; }
check "tail: header"                    "$(head -1 "${W}/tg.csv" | cut -d, -f19,28,29)" "row7_bvceo_compliance,row7_vce_max_V,row7_vce_max_upper_V"
check "tail: hand-computed VCE"         "$(t ok 19) $(t ok 28) $(t ok 29)" "MET 2.125000 2.125259"
check "tail: just above 2.2 V"          "$(t over 19) $(t over 28)" "NOT MET 2.200100"
check "tail: under, upper over"         "$(t bound 19) $(t bound 28)" "WITHIN SAMPLING BOUND 2.199900"
for c in missing errored blankmin blankmax dup; do
  check "tail: ${c} point is not a pass" "$(t ${c} 19) $(t ${c} 29)" "INCOMPLETE nan"
done
check "tail: W complete beside a point missing outside it" "$(t errored 11) $(t errored 18)" "True MET"
check "tail: over the limit on a partial curve" "$(t overhole 19) $(t overhole 4)" "NOT MET False"
check "tail: curve with no values"      "$(t novalue 19) $(t novalue 28) $(t novalue 29)" "NOT GRADED nan nan"
check "tail: summary counts"            "$(grep -c 'row7_bvceo_compliance=INCOMPLETE : 5 corners' "${W}/tsum.txt")" "1"
# the same values as osc_bench.sh's own osc_row7_point (tail frequency 2 * f_osc)
check "tail: upper value agrees with osc_row7_point" \
  "$(bash -c 'source "$1"; osc_row7_point 0.5 5e9 2e-12 0.2 "" 2e-12 1.3 3.3' _ "${HERE}/../osc_bench.sh" | awk '{ printf "%.6f %.6f", $3, $4 }')" \
  "$(t ok 28) $(t ok 29)"
check "no tail columns: nothing appended" "$(head -1 "${W}/g.csv" | awk -F, '{ print NF, $NF }')" "27 row2_floor_pct"
# the bound is the bench's own
cp "${W}/t.csv" "${W}/u.csv"
rung 's/^OSC_ROW7_BVCEO_MIN_V="[^"]*"/OSC_ROW7_BVCEO_MIN_V="2.1"/'
check "bench BVCEO edit reaches the verdict" "$(tcol ok 19)" "NOT MET"

# ---- merge_fleet_units.py carries the two values as appended columns ----------------------------
python3 -I - "${W}" <<'PY'
import json, sys
def unit(proc, tail):
    m = {"t_10_periods": 2e-9, "vdiff_max": 0.25, "vdiff_min": -0.25}
    m.update(tail)
    return {"process": proc, "supply_v": {"vct": 0.0}, "temperature_c": 27, "status": "pass", "diagnostics": [],
            "measurements": [{"name": k, "value": v} for k, v in m.items()]}
for name, corners in (("old", [unit("a", {})]), ("new", [unit("b", {"vtail_min": 1.3, "vtail_max": 1.5})])):
    json.dump({"corners": corners}, open("%s/%s.json" % (sys.argv[1], name), "w"))
PY
merge() { python3 -I "${HERE}/../merge_fleet_units.py" EMPTY "$@" > /dev/null; }
merge "${W}/m-old.csv" "${W}/old.json:o:47:5-10"
merge "${W}/m-mix.csv" "${W}/old.json:o:47:5-10" "${W}/new.json:n:47:5-10:2.970"
check "merge: old report alone keeps the old columns" "$(head -1 "${W}/m-old.csv" | awk -F, '{ print NF, $NF }')" "15 source"
check "merge: mixed header"      "$(head -1 "${W}/m-mix.csv" | cut -d, -f15-)" "source,vtail_min_V,vtail_max_V"
check "merge: mixed values"      "$(tail -n +2 "${W}/m-mix.csv" | cut -d, -f1,15- | tr '\n' ' ')" "a,o,, b,n,1.3,1.5 "
exit "${FAIL}"
