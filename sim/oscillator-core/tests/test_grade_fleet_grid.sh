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
  for v in 0.0 0.3 0.6 0.9 1.2 1.65 1.8 2.4 3.0 3.3; do
    f="$(awk -v v="$v" 'BEGIN { printf "%.6f", 5.4 - 0.8*v/3.3 }')"
    h="$(awk -v v="$v" 'BEGIN { printf "%.6f", 4.8 - 0.8*v/3.3 }')"
    e="$(awk -v v="$v" 'BEGIN { printf "%.6f", 4.6 - 0.6*v/3.3 }')"
    c="$(awk -v v="$v" 'BEGIN { printf "%.6f", 4.4 - 0.4*v/3.3 }')"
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
exit "${FAIL}"
