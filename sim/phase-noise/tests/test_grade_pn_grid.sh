#!/usr/bin/env bash
# Simulator-free known-answer fixture for grade_pn_grid.py (issue #53): grade-on-
# completeness, a corner that fails to oscillate, n_plateau < 3, worst-corner pick,
# and append-only --out; the generator takes its impulse settings from the bench
# (issue #581); and the grid's axes are ONE checked-in declaration that the generator
# and the grader both read (issue #584). Synthetic CSVs only. Prints PASS/FAIL lines.
set -u
# The synthetic grid needs no PDK. Model selection is covered by test_varactor_overlay.sh.
unset PN_SWEEP_VARACTOR
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
G="${HERE}/../grade_pn_grid.py"
SWEEP="${HERE}/../run_pn_sweep.sh"
GEN="${HERE}/../klt-sim/gen_isf_request.py"
READ_PLAN="${HERE}/../klt-sim/read_plan.py"
PN_BENCH="${HERE}/../pn_bench.sh"
AXES="${HERE}/../grid-axes.json"
READER="${HERE}/../grid_axes.py"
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
# step at the wrong instant without reporting anything. Disposable copy of the tree, also
# used by the grid's shared declaration below (issue #584); every run below is from an
# unrelated cwd, which is also what proves each shared file is resolved relative to the
# script rather than the working directory.
TREE="${T}/tree"; SIM="$(cd "${HERE}/../.." && pwd)"
mkdir -p "${TREE}/sim/phase-noise/klt-sim" "${TREE}/cwd"
cp "${GEN}" "${TREE}/sim/phase-noise/klt-sim/"; cp "${PN_BENCH}" "${AXES}" "${READER}" "${G}" "${TREE}/sim/phase-noise/"
mkdir -p "${TREE}/sim/tools"; cp "${HERE}/../../tools/bench_literal.py" "${TREE}/sim/tools/"  # the grader loads it by path (issue #577)
ln -s "${SIM}/lib.sh" "${TREE}/sim/lib.sh"; ln -s "${SIM}/oscillator-core" "${TREE}/sim/oscillator-core"
GENT="${TREE}/sim/phase-noise/klt-sim/gen_isf_request.py"; BENCHT="${TREE}/sim/phase-noise/pn_bench.sh"
AXEST="${TREE}/sim/phase-noise/grid-axes.json"; READERT="${TREE}/sim/phase-noise/grid_axes.py"
GRADERT="${TREE}/sim/phase-noise/grade_pn_grid.py"
OUT="${TREE}/out"
edit_copy() {  # edit_copy <file> <edit>: "-" leaves it, "rm" removes it, else a sed -E script
  case "$2" in -) ;; rm) rm -f "$1" ;; *) sed -i -E "$2" "$1" ;; esac
}
restore_shared() {  # every shared file the tree holds: the bench, the declaration and its reader
  cp "${PN_BENCH}" "${BENCHT}"; cp "${AXES}" "${AXEST}"; cp "${READER}" "${READERT}"
}
run_edited() {  # run_edited <file> <edit> [generator args...]: restore the shared copies,
                # apply the edit to <file>, run the generator with those args from ${TREE}/cwd
  local file="$1" edit="$2"; shift 2
  restore_shared; rm -rf "${OUT}"
  edit_copy "${file}" "${edit}"
  (cd "${TREE}/cwd" && python3 "${GENT}" "$@") > "${T}/gen.txt" 2>&1
}
rungen() { local edit="$1"; shift; run_edited "${BENCHT}" "${edit}" "${OUT}" "$@"; }  # <bench edit> [generator args...]
rungen_axes() { run_edited "${AXEST}" "$@"; }                                      # <declaration edit> [generator args...]
rungrade() {  # rungrade <edit> <corners csv> [<file>, the declaration by default>]: the tree's
              # grader on that table from ${TREE}/cwd over the edited copy; its report in
              # ${T}/grade.txt, --out at ${T}/graded.csv
  restore_shared; edit_copy "${3:-${AXEST}}" "$1"; rm -f "${T}/graded.csv"
  (cd "${TREE}/cwd" && python3 "${GRADERT}" "$2" --out "${T}/graded.csv") > "${T}/grade.txt" 2>&1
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

# ---- the grid's axes are declared once, and the generator and the grader both read it (584) ----
# grid-axes.json, beside the grader, holds the row-10/11 grid's four ordered axes. Each script
# reads it relative to itself through grid_axes.py, the one reader beside the declaration (issue
# 616), and carries no copy of the literals or of their reading, so ONE edit moves the preview,
# the transient grid, the all-corner noise requests and the grader's expected set together. With
# a private copy per script, the generator alone could be moved to 124 C: it still planned 135
# corners, and a passing measurement for every one of them graded INCOMPLETE, 45 corners missing
# and 45 unexpected, because the grader still expected 125 C. This fixture's own enumeration of
# the grid (full(), above) stays independent of the file and is what the edited preview is
# compared against.
if grep -nE '^ *(MOS|CAP|HBT|TEMPS) *= *[\[{]' "${GEN}" "${G}" "${READER}" >/dev/null; then
  fail "the axis literals are declared in a script again, not only in grid-axes.json"
else
  pass "neither the generator, the grader nor the shared reader declares the axis literals"
fi
# The reading is written once as well (issue 616): with the validation duplicated per script, a
# change to the permitted names, the temperatures or the diagnostics could land on one side only.
if [[ "$(grep -l 'repeats a value' "${GEN}" "${G}" "${READER}" 2>/dev/null)" == "${READER}" ]]; then
  pass "the declaration is validated once, in the shared reader"
else
  fail "the declaration's validation is written outside grid_axes.py again"
fi
HOT='s/ 125\]/ 124]/'   # the declaration's hot endpoint, 125 -> 124 C: the reproduction above
hot_expected() { sed 's/ 125$/ 124/' "$T/expected"; }

# intact: the tree's grader, from the unrelated cwd, still grades only a complete table
rungrade - "$T/ok.csv" &&
  has "declaration intact: the grader grades the complete table" "$(cat "${T}/grade.txt")" "corners expected 135, present 135, valid 135"
rungrade - "$T/partial.csv" &&
  has "declaration intact: a partial table still grades nothing" "$(cat "${T}/grade.txt")" "row 4: INCOMPLETE"

# ONE edit of the declaration moves the generator: the preview ...
rungen_axes "${HOT}" --list
if cmp -s <(hot_expected) "${T}/gen.txt"; then
  pass "declaration edit reaches the preview: every corner, in order, at the new endpoint"
else
  fail "declaration edit did not move the preview: $(head -c 300 "${T}/gen.txt")"
fi
# ... the transient grid's plan ...
rungen_axes "${HOT}" --grid "$T/units.csv" "${OUT}" --nper 9 &&
  python3 "${READ_PLAN}" "${OUT}/grid-plan.csv" process temp_c > "${T}/planned-hot" &&
  cmp -s <(hot_expected) "${T}/planned-hot" &&
  pass "declaration edit reaches the transient grid's plan" ||
  fail "declaration edit did not move the transient grid's plan: $(head -c 300 "${T}/gen.txt")"
# ... and the all-corner noise request's axes.
rungen_axes "${HOT}" "${OUT}" --noise tank --all-corners
has "declaration edit reaches the all-corner noise request's temperatures" \
  "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["corners"]["temperature_c"])' \
    "${OUT}/request-noise-tank-grid.json" 2>&1)" '\[-40, 27, 124\]'

# ... and the grader with it: the grid the declaration now declares is complete and grades --
# the reproduction, with every planned unit passing -- while the fixture's own 125 C table is
# no longer what it expects. The expected set follows the declaration, never the table.
{ head -n 1 "$T/ok.csv"
  awk '{print $1 "," $2 ",pass,-120,-140,0.2,0.42,3,1e-13,4.2e9,job1,log"}' <(hot_expected); } > "${T}/hot.csv"
rungrade "${HOT}" "$T/hot.csv" &&
  hasnt "declaration edit: the grid it declares is not INCOMPLETE" "$(cat "${T}/grade.txt")" "INCOMPLETE" ||
  fail "declaration edit: the grader did not grade the grid the declaration declares: $(head -c 300 "${T}/grade.txt")"
has "declaration edit: the grader expects every declared corner" "$(cat "${T}/grade.txt")" "corners expected 135, present 135, valid 135"
has "declaration edit: row 4 is graded on it" "$(cat "${T}/grade.txt")" "TARGET AND STRETCH BOTH MET"
has "declaration edit: the verdict is written" "$(cat "${T}/graded.csv" 2>&1)" "True,1 MHz"
rungrade "${HOT}" "$T/ok.csv"
has "declaration edit: the table does not define the expected set" "$(cat "${T}/grade.txt")" "corners expected 135, present 90, valid 90"
has "declaration edit: the old endpoint is unexpected" "$(cat "${T}/grade.txt")" "unexpected corners (not in the 135-point set)"
has "declaration edit: the new one is missing from the old table" "$(cat "${T}/grade.txt")" "MISSING  tt_typ_typ 124C"
has "declaration edit: nothing is graded from the old grid" "$(cat "${T}/grade.txt")" "row 4: INCOMPLETE"

# A process axis is read the same way: with sf gone from MOS the declaration is a 108-corner grid.
rungen_axes 's/"sf", //' --list
if [[ "$(wc -l < "${T}/gen.txt")" -eq 108 ]] && cmp -s "${T}/gen.txt" <(grep -v '^sf_' "$T/expected"); then
  pass "declaration edit on a process axis reaches the preview"
else
  fail "declaration edit on a process axis did not move the preview: $(head -c 300 "${T}/gen.txt")"
fi
rungen_axes 's/"sf", //' "${OUT}" --noise tail --all-corners
python3 -c 'import json, sys; print("\n".join(p["name"] for p in json.load(open(sys.argv[1]))["corners"]["process"]))' \
  "${OUT}/request-noise-tail-grid.json" > "${T}/noise-processes" 2>&1
if cmp -s "${T}/noise-processes" <(grep -v '^sf_' "$T/expected" | awk '{print $1}' | uniq); then
  pass "declaration edit on a process axis reaches the all-corner noise request's processes, in order"
else
  fail "declaration edit on a process axis did not move the noise request's processes: $(head -c 300 "${T}/noise-processes")"
fi
rungrade 's/"sf", //' "$T/ok.csv"
has "declaration edit on a process axis reaches the grader" "$(cat "${T}/grade.txt")" "corners expected 108, present 108, valid 108"
has "declaration edit on a process axis: the sf rows are unexpected" "$(cat "${T}/grade.txt")" "unexpected corners (not in the 108-point set)"

# ---- the no-argument preview has ONE grid size, the generated plan's (issue 641) ---------------
# With no argument the entry point writes a plan to a scratch directory and prints the generator's
# own summary of it -- corners, units, cost and fallback count, all from the plan rows -- then the
# rounded estimate --submit's acknowledgement is held to, and the command guidance. No second,
# fixed-dimension summary and no smoke extrapolation stands beside it, so an edit to the axes or to
# the bench's charge lists cannot leave a stale count or a stale fleet figure next to the live one.
# The tree's entry point joins the tree here; every run is from the unrelated cwd, on the synthetic
# carrier table (27 C per process, so every corner is on the fallback carrier), and what the preview
# prints is compared with the plan the same tree wrote.
cp "${SWEEP}" "${TREE}/sim/phase-noise/"; cp "${READ_PLAN}" "${TREE}/sim/phase-noise/klt-sim/"
SWEEPT="${TREE}/sim/phase-noise/run_pn_sweep.sh"
runsweep() {  # runsweep <declaration edit> [entry point args...]: restore the shared copies, apply
              # the edit to the declaration, run the tree's entry point from ${TREE}/cwd; the run's
              # output in ${T}/sweep.txt
  local edit="$1"; shift
  restore_shared; edit_copy "${AXEST}" "${edit}"
  (cd "${TREE}/cwd" && PN_SWEEP_F0_UNITS="${T}/units.csv" bash "${SWEEPT}" "$@") > "${T}/sweep.txt" 2>&1
}
plan_sum() {  # plan_sum <plan dir> <column>: that column of grid-plan.csv summed over its rows, as
              # the entry point's estimate sums the cost (read_plan.py --number, then awk)
  python3 "${READ_PLAN}" "$1/grid-plan.csv" "$2" --number "$2" | awk '{ s += $1 } END { printf "%.0f", s }'
}
preview() {  # preview <label> <declaration edit> <the corner count the fixture enumerates itself>
  local label="$1" plan="${T}/plan-preview" out corners units est n rc
  runsweep "$2" --generate "${plan}" || { fail "${label}: --generate failed: $(head -c 300 "${T}/sweep.txt")"; return; }
  corners="$(python3 "${READ_PLAN}" "${plan}/grid-plan.csv" process | wc -l | tr -d ' ')"
  units="$(plan_sum "${plan}" n_units)"; est="$(plan_sum "${plan}" cost_cpu_h)"
  runsweep "$2"; rc=$?; out="$(cat "${T}/sweep.txt")"
  if [[ ${rc} -eq 0 ]]; then pass "${label}: the preview runs"
  else fail "${label}: the preview exited ${rc}: ${out:0:300}"; fi
  n="$(grep -c '^grid: ' "${T}/sweep.txt")"
  if [[ "${n}" == 1 ]]; then pass "${label}: one grid summary, and no second one beside it"
  else fail "${label}: ${n} grid summary lines: ${out:0:300}"; fi
  has "${label}: the plan's corner and unit counts" "${out}" "grid: ${corners} corners, ${units} units"
  if [[ "${corners}" == "$3" ]]; then pass "${label}: ...and the plan has the ${3} corners the fixture enumerates"
  else fail "${label}: the plan has ${corners} corners, the fixture enumerates ${3}"; fi
  has "${label}: the rounded plan cost, which is what --submit acknowledges" "${out}" "estimated cost: ${est} CPU-h of circuit time"
  has "${label}: the command guidance" "${out}" "nothing was run. --generate OUTDIR, --submit OUTDIR, --reduce OUTDIR, --grade OUTDIR/corners.csv."
  has "${label}: points at the README for the fleet timing and the waveform volume" "${out}" "README 'graded grid', 'Cost, measured'"
  hasnt "${label}: no fixed-dimension summary" "${out}" "6 units/corner"
  hasnt "${label}: no smoke extrapolation" "${out}" "MEASURED ON THE FLEET"
}
preview "declared axes" - "$(wc -l < "${T}/expected" | tr -d ' ')"
# At 295 periods the reduced grid costs 11358.5 CPU-h, so the cost also contains "135".
PN_SWEEP_NPER=295 preview "sf omitted" 's/"sf", //' "$(grep -vc '^sf_' "${T}/expected")"
hasnt "sf omitted: the preview never states the declared grid's size" "$(cat "${T}/sweep.txt")" "135 corners"

# Both go through that one reader (issue 616): an edit to its copy in the tree -- dropping the
# last temperature -- reaches the preview and the grader alike, so no script can carry a private
# reading of the declaration that drifts from the other's.
DROP_LAST_TEMP='s/^    return axes$/    return axes[:3] + [axes[3][:-1]]/'
run_edited "${READERT}" "${DROP_LAST_TEMP}" --list
if cmp -s "${T}/gen.txt" <(grep -v ' 125$' "${T}/expected"); then
  pass "reader edit reaches the preview"
else
  fail "reader edit did not reach the preview: $(head -c 300 "${T}/gen.txt")"
fi
rungrade "${DROP_LAST_TEMP}" "$T/ok.csv" "${READERT}"
has "reader edit reaches the grader" "$(cat "${T}/grade.txt")" "corners expected 90, present 90, valid 90"
has "reader edit: the dropped endpoint is unexpected to the grader" "$(cat "${T}/grade.txt")" "unexpected corners (not in the 90-point set)"

# A missing or malformed declaration stops both scripts: non-zero, a diagnostic naming it, no
# traceback, and no deck or verdict written.
axes_refused() {  # axes_refused <label> <token the diagnostic must name> <declaration edit>
  local label="$1" log rc
  rungen_axes "$3" --probe; rc=$?; log="$(cat "${T}/gen.txt")"
  if [[ ${rc} -ne 0 && ! -e "${OUT}/vco_isf_body.spice" && ! -e "${OUT}/request-isf-post79.json" ]] &&
     ! grep -q "Traceback" <<<"${log}"; then
    pass "${label}: generator refuses, writes no deck, no traceback"
  else
    fail "${label}: generator rc=${rc}, log: $(head -c 300 "${log}")"
  fi
  has "${label}: generator names it" "${log}" "$2"
  rungrade "$3" "$T/ok.csv"; rc=$?; log="$(cat "${T}/grade.txt")"
  if [[ ${rc} -ne 0 && ! -e "${T}/graded.csv" ]] && ! grep -q "Traceback" <<<"${log}"; then
    pass "${label}: grader refuses, writes no verdict, no traceback"
  else
    fail "${label}: grader rc=${rc}, log: $(head -c 300 "${log}")"
  fi
  has "${label}: grader names it" "${log}" "$2"
}
axes_refused "declaration missing" "grid-axes.json" rm
axes_refused "declaration not JSON" "grid-axes.json" 's/.*/{/'
axes_refused "axis missing" "axis hbt" '/"hbt":/d'
axes_refused "axis empty" "axis temp_c" 's/"temp_c": \[[^]]*\]/"temp_c": []/'
axes_refused "axis repeats a value" "axis mos" 's/"ss"/"tt"/'
axes_refused "process value is not a bare name" "axis mos" 's/"tt"/"tt_typ"/'
axes_refused "temperature is not an integer" "axis temp_c" 's/ 125\]/ "125"]/'
# ---- row 4's bounds are read from pn_bench.sh, never restated (issue #577) --------------------
# A bound moved in the bench reaches the verdict; a bound the bench no longer states as one
# plain literal stops the grader before it writes anything. The grader joins the tree above
# with the helper it loads (copied in with the tree above); every run is from the unrelated cwd.
GT="${GRADERT}"
full -104.5 > "$T/low.csv"
rung() {  # rung <bench edit ("-" none)>: restore the shared copies, apply the edit, grade low.csv
  local edit="$1"
  restore_shared; rm -f "${T}/tg.csv"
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
