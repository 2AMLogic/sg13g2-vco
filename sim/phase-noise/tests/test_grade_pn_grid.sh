#!/usr/bin/env bash
# Simulator-free known-answer fixture for grade_pn_grid.py (issue #53): grade-on-
# completeness, a corner that fails to oscillate, n_plateau < 3, worst-corner pick,
# and append-only --out. Synthetic CSVs only. Prints PASS/FAIL lines.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
G="${HERE}/../grade_pn_grid.py"
SWEEP="${HERE}/../run_pn_sweep.sh"
GEN="${HERE}/../klt-sim/gen_isf_request.py"
READ_PLAN="${HERE}/../klt-sim/read_plan.py"
PN_BENCH="${HERE}/../pn_bench.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fails=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; fails=$((fails + 1)); }
has() { if grep -q -- "$3" <<<"$2"; then pass "$1"; else fail "$1: no '$3' in: $2"; fi; }
hasnt() { if grep -q -- "$3" <<<"$2"; then fail "$1: unexpected '$3'"; else pass "$1"; fi; }

# full(L1) : all 135 corners valid at -L1 dBc/Hz @ 1 MHz (10 MHz = L1 - 20)
full() { python3 - "$1" <<'PY'
import sys
l1 = float(sys.argv[1])
print("process,temp_c,status,l_1mhz_dbc,l_10mhz_dbc,l_1mhz_sd_db,inductor_bar_db,n_plateau_min,plateau_ripple_max_s,f0_hz,job_id,raw_log")
for m in "tt ss ff sf fs".split():
  for c in "typ bcs wcs".split():
    for h in "typ bcs wcs".split():
      for t in (-40, 27, 125):
        print(f"{m}_{c}_{h},{t},pass,{l1:g},{l1-20:g},0.2,0.42,3,1e-13,4.2e9,job1,log")
PY
}

full -100 > "$T/ok.csv"
out="$(python3 "$G" "$T/ok.csv")"
has "complete grid is graded" "$out" "row 4 @ 1 MHz"
has "miss reported" "$out" "TARGET NOT MET"
hasnt "complete grid not INCOMPLETE" "$out" "INCOMPLETE"

full -120 > "$T/good.csv"
has "both stretch met" "$(python3 "$G" "$T/good.csv")" "TARGET AND STRETCH BOTH MET"

# one corner worse: worst-corner pick, and -105.1 vs target -105 is bar-sensitive
sed 's/^ss_wcs_wcs,125,pass,-120,-140/ss_wcs_wcs,125,pass,-105.1,-125.1/' "$T/good.csv" > "$T/worst.csv"
out="$(python3 "$G" "$T/worst.csv")"
has "worst corner named" "$out" "worst -105.10 dBc/Hz at ss_wcs_wcs 125C"
has "bar-sensitive flagged" "$out" "BAR-SENSITIVE"

# partial grid grades nothing
head -n 100 "$T/ok.csv" > "$T/partial.csv"
out="$(python3 "$G" "$T/partial.csv")"
has "partial grid INCOMPLETE" "$out" "INCOMPLETE"
has "partial lists missing" "$out" "MISSING"
hasnt "partial grades no offset" "$out" "row 4 @"

# a corner that fails to oscillate is listed with its raw log, not dropped
sed 's/^tt_typ_typ,125,pass,-100,-120,0.2,0.42,3,1e-13,4.2e9,job1,log/tt_typ_typ,125,no_oscillation,,,,,,,,job9,logs\/hot.log/' "$T/ok.csv" > "$T/noosc.csv"
out="$(python3 "$G" "$T/noosc.csv")"
has "failed corner listed" "$out" "INVALID  tt_typ_typ 125C: status=no_oscillation raw_log=logs/hot.log"
has "failed corner blocks grading" "$out" "INCOMPLETE"

# degenerate plateau (n_plateau < 3) blocks grading
sed 's/^ff_typ_typ,27,pass,-100,-120,0.2,0.42,3,/ff_typ_typ,27,pass,-100,-120,0.2,0.42,1,/' "$T/ok.csv" > "$T/plat.csv"
has "n_plateau<3 blocks" "$(python3 "$G" "$T/plat.csv")" "n_plateau_min=1 < 3"

# non-finite L on a pass row
sed 's/^fs_typ_bcs,-40,pass,-100,-120/fs_typ_bcs,-40,pass,nan,nan/' "$T/ok.csv" > "$T/nan.csv"
has "NaN pass row blocks" "$(python3 "$G" "$T/nan.csv")" "non-finite L"

# --out is append-only
python3 "$G" "$T/ok.csv" --out "$T/g.csv" >/dev/null
has "out written" "$(cat "$T/g.csv")" "graded,offset"
has "out refuses overwrite" "$(python3 "$G" "$T/ok.csv" --out "$T/g.csv" 2>&1)" "append-only"
python3 "$G" "$T/partial.csv" --out "$T/g2.csv" >/dev/null
has "partial out says INCOMPLETE" "$(cat "$T/g2.csv")" "False,,,,INCOMPLETE"

# Compare the preview byte-for-byte with the fixture's independently enumerated grid.
awk -F, 'NR > 1 {print $1, $2}' "$T/ok.csv" > "$T/expected"
mkdir "$T/list-cwd"
if (cd "$T/list-cwd" && PN_SWEEP_F0_UNITS="$T/missing.csv" "$SWEEP" --list) > "$T/preview" &&
   cmp "$T/expected" "$T/preview"; then
  pass "preview lists every expected corner in order without carrier data"
else
  fail "preview differs from expected grid or needs carrier data"
fi
[[ -z "$(ls -A "$T/list-cwd")" ]] && pass "preview creates no files" || fail "preview created files"

mkdir "$T/gen-list-cwd"
if (cd "$T/gen-list-cwd" && python3 "$GEN" --list) > "$T/gen-preview" &&
   cmp "$T/expected" "$T/gen-preview" && [[ -z "$(ls -A "$T/gen-list-cwd")" ]]; then
  pass "generator --list prints the expected grid in order and creates no files"
else
  fail "generator --list failed, changed the expected grid, or created files"
fi

# A synthetic carrier at 27 C per process suffices for the generator's fallback.
awk -F, 'BEGIN {print "process,temp_C,vct_V,status,f_osc_GHz_from_10_periods"}
         $2 == 27 {print $1 ",27,1.65,pass,4.2"}' "$T/ok.csv" > "$T/units.csv"
if PN_SWEEP_F0_UNITS="$T/units.csv" "$SWEEP" --generate "$T/plan" > /dev/null &&
   python3 "$READ_PLAN" "$T/plan/grid-plan.csv" process temp_c > "$T/planned" &&
   cmp "$T/planned" "$T/preview"; then
  pass "preview matches the generated plan in order"
else
  fail "preview differs from generated plan or generation failed"
fi

# ---- the generator takes its impulse settings from the bench (issue #581) -------------
# The pilot renders from pn_bench.sh and the fleet reducer reads every deck against
# pn_init_schedule out of the same file, so the generator must read its schedule there too:
# with private copies, a bench edit moved the reducer and left the deck behind, reading each
# step at the wrong instant without reporting anything. Disposable copy of the tree; every
# run below is from an unrelated cwd, which is also what proves the bench is resolved
# relative to the generator rather than the working directory.
TREE="${T}/tree"; SIM="$(cd "${HERE}/../.." && pwd)"
mkdir -p "${TREE}/sim/phase-noise/klt-sim" "${TREE}/cwd"
cp "${GEN}" "${TREE}/sim/phase-noise/klt-sim/"; cp "${PN_BENCH}" "${TREE}/sim/phase-noise/"
ln -s "${SIM}/lib.sh" "${TREE}/sim/lib.sh"; ln -s "${SIM}/oscillator-core" "${TREE}/sim/oscillator-core"
GENT="${TREE}/sim/phase-noise/klt-sim/gen_isf_request.py"; BENCHT="${TREE}/sim/phase-noise/pn_bench.sh"
OUT="${TREE}/out"
rungen() {  # rungen <bench edit> [generator args...]: restore the bench copy, apply
            # the edit ("-" none, "rm" remove the file, else a sed -E script), run from ${TREE}/cwd
  local edit="$1"; shift
  cp "${PN_BENCH}" "${BENCHT}"; rm -rf "${OUT}"
  case "${edit}" in
    -) ;;
    rm) rm -f "${BENCHT}" ;;
    *) sed -i -E "${edit}" "${BENCHT}" ;;
  esac
  (cd "${TREE}/cwd" && python3 "${GENT}" "${OUT}" "$@") > "${T}/gen.txt" 2>&1
}
reducer_times() {  # <f0> <nper>: pn_init_schedule's PN_IMP_TIMES, sourced as reduce_isf_fleet.sh does
  ( SIM_DIR="${TREE}/sim"; EXPERIMENT_DIR="${TREE}/sim/phase-noise"
    # shellcheck disable=SC1091
    source "${SIM_DIR}/lib.sh"
    # shellcheck disable=SC1091
    source "${SIM_DIR}/oscillator-core/osc_bench.sh"
    # shellcheck disable=SC1091
    source "${EXPERIMENT_DIR}/pn_bench.sh"
    # shellcheck disable=SC2034  # read by the sourced pn_init_schedule
    PN_F0_NOM="$1"
    # shellcheck disable=SC2034
    PN_IMP_NPER="$2"; pn_init_schedule; printf '%s\n' "${PN_IMP_TIMES}" )
}
generated_peaks() {  # every impulse apex of the tank PWL, one %.12e per line
  awk '/^IISFD/ { sub(/^.*PWL\(/, ""); for (i = 5; i <= NF; i += 6) printf "%.12e\n", $i; exit }' \
    "${OUT}/vco_isf_body.spice"
}
same_times() {  # <peaks> <reducer times>: same count, every peak within 1e-9 (relative) of its own
  awk 'NR == FNR { g[FNR] = $1; n = FNR; next } { r[FNR] = $1; m = FNR }
       END { if (n == 0 || n != m) exit 1
             for (i = 1; i <= n; i++) if (g[i] - r[i] > 1e-9 * r[i] || r[i] - g[i] > 1e-9 * r[i]) exit 1 }' "$1" "$2"
}

# ONE bench timing literal moved: the deck follows, peak for peak, where the reducer's own
# pn_init_schedule puts the impulses at the same carrier and spacing.
rungen 's/^PN_IMP_T1="[^"]*"/PN_IMP_T1="3.7e-9"/' --probe --f0 4.2e9 --nper 9
if ! grep -q '^PN_IMP_T1="3.7e-9"' "${BENCHT}" || grep -q '^PN_IMP_T1="3.7e-9"' "${PN_BENCH}"; then
  fail "bench edit: PN_IMP_T1 could not be moved to 3.7e-9 in the copy (bench literal changed?)"
elif generated_peaks > "${T}/gen.times" && tr ',' '\n' < <(reducer_times 4.2e9 9) > "${T}/red.times" &&
     same_times "${T}/gen.times" "${T}/red.times"; then
  pass "bench edit reaches the deck: generated impulse peaks equal pn_init_schedule's times"
else
  fail "bench edit: generated peaks differ from pn_init_schedule (generator: $(tr '\n' ' ' < "${T}/gen.times" 2>/dev/null)| reducer: $(tr '\n' ' ' < "${T}/red.times" 2>/dev/null)| log: $(head -c 300 "${T}/gen.txt"))"
fi

# The charge lists are the bench's too: a shorter tank list is a shorter param axis.
rungen 's/^PN_TANK_DQ_LIST=.*/PN_TANK_DQ_LIST="4e-15 -4e-15"/' --f0 4.2e9 --nper 9
has "bench charge list reaches the unit count" "$(cat "${T}/gen.txt")" "units=4"
has "bench charge list reaches the request params" \
  "$(python3 -c 'import json, sys; p = json.load(open(sys.argv[1]))["corners"]["params"]; print(",".join(map(str, p["dqd"])), ",".join(map(str, p["dqt"])))' \
    "${OUT}/request-isf-post79.json" 2>&1)" "0.0,4e-15,-4e-15,0.0 0.0,0.0,0.0,4e-15"

# An unreadable, undeclared or malformed setting stops the generator with a diagnostic that
# names it -- no traceback, and no transient deck or request written.
diagnosed() {  # <label> <token the diagnostic must name> <bench edit>
  local label="$1" log
  rungen "$3" --probe
  if [[ $? -eq 0 ]]; then fail "${label}: generator exited 0"; return; fi
  log="$(cat "${T}/gen.txt")"
  has "${label}: diagnostic names the setting" "${log}" "$2"
  hasnt "${label}: no traceback" "${log}" "Traceback"
  if [[ ! -e "${OUT}/vco_isf_body.spice" && ! -e "${OUT}/request-isf-post79.json" ]]; then
    pass "${label}: no transient deck written"; else fail "${label}: wrote a deck under ${OUT}"; fi
}
diagnosed "bench file missing" "pn_bench.sh" rm
diagnosed "undeclared setting" "PN_IMP_T1" '/^PN_IMP_T1=/d'
diagnosed "non-numeric literal" "PN_IMP_T1" 's/^PN_IMP_T1=.*/PN_IMP_T1="not-a-time"/'
diagnosed "non-integer impulse count" "PN_N_IMP" 's/^PN_N_IMP=.*/PN_N_IMP="ten"/'
diagnosed "malformed charge list" "PN_TANK_DQ_LIST" 's/^PN_TANK_DQ_LIST=.*/PN_TANK_DQ_LIST="4e-15 -4e-15 eight"/'
diagnosed "non-positive half-width" "PN_IMP_HW" 's/^PN_IMP_HW=.*/PN_IMP_HW="0"/'

# ---- row 4's bounds are read from pn_bench.sh, never restated (issue #577) --------------------
# A bound moved in the bench reaches the verdict; a bound the bench no longer states as one
# plain literal stops the grader before it writes anything. The grader joins the tree above
# with the helper it loads; every run is from the unrelated cwd.
mkdir -p "${TREE}/sim/tools"
cp "${G}" "${TREE}/sim/phase-noise/"; cp "${HERE}/../../tools/bench_literal.py" "${TREE}/sim/tools/"
GT="${TREE}/sim/phase-noise/grade_pn_grid.py"
full -104.5 > "$T/low.csv"
rung() {  # rung <bench edit ("-" none)>: restore the bench copy, apply the edit, grade low.csv
  local edit="$1"
  cp "${PN_BENCH}" "${BENCHT}"; rm -f "${T}/tg.csv"
  [[ "${edit}" == "-" ]] || sed -i -E "${edit}" "${BENCHT}"
  (cd "${TREE}/cwd" && python3 "${GT}" "${T}/low.csv" --out "${T}/tg.csv") > "${T}/tree.txt" 2>&1
}
at1m() { grep '^row 4 @ 1 MHz' "${T}/tree.txt"; }
rung -
has "unedited bench copy: the target is read"  "$(at1m)" "target -105 / stretch -115; "
has "unedited bench copy: -104.5 misses"       "$(at1m)" "TARGET NOT MET"
# The 1 MHz target alone moved to -104 in the bench: -104.5 dBc/Hz now meets the target, not
# the stretch, and the 10 MHz bounds did not move.
rung 's/^PN_ROW4_1M_TARGET="[^"]*"/PN_ROW4_1M_TARGET="-104"/'
has "bench edit reaches the verdict"            "$(at1m)" "target -104 / stretch -115; "
has "bench edit: target met, stretch not"       "$(at1m)" "TARGET MET / STRETCH NOT MET"
has "bench edit leaves the 10 MHz bounds"       "$(cat "${T}/tree.txt")" "target -125 / stretch -135"
refused() {  # refused <label> <constant> <bench edit>
  local label="$1" var="$2" rc
  rung "$3"; rc=$?
  if [[ ${rc} -ne 0 ]]; then pass "${label}: nonzero exit"; else fail "${label}: grader exited 0"; fi
  has "${label}: diagnostic names the constant" "$(cat "${T}/tree.txt")" "${var}"
  has "${label}: diagnostic names the bench"    "$(cat "${T}/tree.txt")" "pn_bench.sh"
  hasnt "${label}: no traceback"                "$(cat "${T}/tree.txt")" "Traceback"
  if [[ ! -e "${T}/tg.csv" ]]; then pass "${label}: no verdict file written"; else fail "${label}: wrote ${T}/tg.csv"; fi
}
refused "missing constant"       PN_ROW4_1M_TARGET   '/^PN_ROW4_1M_TARGET=/d'
# shellcheck disable=SC2016  # the ${S} must reach the bench copy unexpanded
refused "expansion, not literal" PN_ROW4_10M_STRETCH 's/^PN_ROW4_10M_STRETCH=.*/PN_ROW4_10M_STRETCH="${S}"/'
refused "not a number"           PN_ROW4_1M_STRETCH 's/^PN_ROW4_1M_STRETCH=.*/PN_ROW4_1M_STRETCH="quiet"/'
[[ "$("$SWEEP" --submit 2>&1 | head -n1)" == usage* ]] && pass "submit needs a dir" || fail "submit needs a dir"

echo "${fails} failure(s)"
[[ ${fails} -eq 0 ]]
