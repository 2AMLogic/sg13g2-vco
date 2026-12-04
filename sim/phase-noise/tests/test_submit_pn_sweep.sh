#!/usr/bin/env bash
# Simulator-free DRIVER-BOUNDARY fixture for run_pn_sweep.sh --submit (issue
# #550): the batch handed to `klt sim --batch-set` is exactly the requests
# grid-plan.csv names -- one per planned (process, temp) pair, at the path the
# generator wrote it to -- and nothing else that happens to be under OUTDIR.
# It generates the real 135-corner grid on a synthetic carrier table and runs
# the real entry point against a recording `klt` stub on PATH. No simulator, no
# PDK, no fleet: the stub only writes its arguments down.
#
# Asserted:
#   * clean grid: the argument list is the one the runner has always sent --
#     every request under OUTDIR in sorted path order, i.e. the plan's own
#     corners and no others, between the same fixed flags -- announced with
#     that count and the plan's cost, and the receipt is klt's output;
#   * a corner copied under a nested backup directory changes nothing
#     (byte-identical argument list);
#   * a planned request removed while that copy remains: the missing corner is
#     named, the exit is non-zero, the stub is never invoked and no receipt is
#     written -- a copy stored elsewhere cannot stand in for the priced request;
#   * restored: the clean argument list again;
#   * the cost acknowledgement is unchanged: none -> a refusal naming the value
#     to set; exactly that value -> submitted; one CPU-h less -> refused.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SWEEP="${HERE}/../run_pn_sweep.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fails=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; fails=$((fails + 1)); }
has() { if grep -q -- "$3" <<<"$2"; then pass "$1"; else fail "$1: no '$3' in: $(head -c 400 <<<"$2")"; fi; }
hasnt() { if grep -q -- "$3" <<<"$2"; then fail "$1: unexpected '$3'"; else pass "$1"; fi; }
eq() { if [[ "$2" == "$3" ]]; then pass "$1"; else fail "$1: got '$2', want '$3'"; fi; }
ne() { if [[ "$2" != "$3" ]]; then pass "$1"; else fail "$1: unexpectedly '$2'"; fi; }
same() { if cmp -s "$2" "$3"; then pass "$1"; else
           fail "$1: $(basename "$2") differs from $(basename "$3")"; fi; }
out() { cat "${T}/out-$1.txt"; }
calls() { wc -l < "${T}/calls.txt" | tr -d ' '; }
paths() { grep 'request-isf-post79\.json$' "${T}/args-$1.txt"; }  # the request paths, in order

# The dispatch order is `sort`'s: pin the collation so the known-answer order below is fixed.
export LC_ALL=C

# ---- the grid: 135 corners on a synthetic carrier (27 C per process -> the fallback) -----
PLAN="${T}/plan"
{ echo "process,temp_C,vct_V,status,f_osc_GHz_from_10_periods"
  for m in tt ss ff sf fs; do for c in typ bcs wcs; do for h in typ bcs wcs; do
    echo "${m}_${c}_${h},27,1.65,pass,4.2"; done; done; done; } > "${T}/units.csv"
if PN_SWEEP_F0_UNITS="${T}/units.csv" "${SWEEP}" --generate "${PLAN}" > "${T}/gen.txt" 2>&1 &&
   [[ -d "${PLAN}/ff_bcs_bcs_27C" ]]; then
  pass "--generate wrote the 135-corner grid"
else
  fail "--generate failed: $(head -c 300 "${T}/gen.txt")"
  echo "${fails} failure(s)"; exit 1
fi

# ---- the recording stub, first on PATH so the real klt is never reached ------------------
BIN="${T}/bin"; mkdir -p "${BIN}"
cat > "${BIN}/klt" <<'STUB'
#!/usr/bin/env bash
# klt stub: one argument per line into $STUB_ARGS, one line per call into
# $STUB_CALLS. Contacts nothing.
printf '%s\n' "$@" > "${STUB_ARGS:?}"
echo call >> "${STUB_CALLS:?}"
echo '{"stub": true}'
STUB
chmod +x "${BIN}/klt"
if [[ "$(PATH="${BIN}:${PATH}" command -v klt)" != "${BIN}/klt" ]]; then
  fail "klt does not resolve to the stub: refusing to run --submit at all"
  echo "${fails} failure(s)"; exit 1
fi

# submit <label> <PN_SWEEP_ACK_CPU_H, empty for none> [OUTDIR, default the generated grid]:
# the real --submit, run from the fixture dir. The stub's arguments land in
# args-<label>, the runner's output in out-<label>; prints nothing.
submit() {
  : > "${T}/calls.txt"; rm -f "${T}/args-$1.txt"
  ( cd "${T}" && PATH="${BIN}:${PATH}" STUB_ARGS="${T}/args-$1.txt" STUB_CALLS="${T}/calls.txt" \
      env -u PN_SWEEP_ACK_CPU_H ${2:+"PN_SWEEP_ACK_CPU_H=$2"} "${SWEEP}" --submit "${3:-${PLAN}}" ) \
      > "${T}/out-$1.txt" 2>&1
}

# ---- clean grid: what the runner has always sent ------------------------------------------
# Every request under OUTDIR, sorted by path: the pre-#550 discovery, which on a clean
# tree is the plan's own corners.
mapfile -t SENT < <(find "${PLAN}" -name request-isf-post79.json | sort)
printf '%s\n' "${SENT[@]}" > "${T}/expected-paths.txt"
awk -F, 'NR > 1 { print $1 "_" $2 "C" }' "${PLAN}/grid-plan.csv" | sort > "${T}/planned-dirs.txt"
sed 's|/request-isf-post79\.json$||; s|^.*/||' "${T}/expected-paths.txt" | sort > "${T}/sent-dirs.txt"
same "the clean batch is exactly the plan's corners" "${T}/planned-dirs.txt" "${T}/sent-dirs.txt"
eq "  ...135 of them" "$(wc -l < "${T}/expected-paths.txt" | tr -d ' ')" "135"

submit clean 999999; rc=$?
eq "clean grid submits (exit 0)" "${rc}" "0"
eq "klt is invoked once" "$(calls)" "1"
paths clean > "${T}/paths-clean.txt"
same "request list and order are the runner's sorted-path list" "${T}/expected-paths.txt" "${T}/paths-clean.txt"
eq "  ...sorted by path, so within a corner set: -40C, 125C, 27C" "$(head -n 3 "${T}/paths-clean.txt" | sed 's|^.*/plan/||')" \
   $'ff_bcs_bcs_-40C/request-isf-post79.json\nff_bcs_bcs_125C/request-isf-post79.json\nff_bcs_bcs_27C/request-isf-post79.json'
eq "klt is invoked as before: sim --batch-set <paths> --max-in-flight 4 --capacity-retries 5 --wait-for-capacity 600 --submit-only --format json" \
   "$(head -n 2 "${T}/args-clean.txt"; tail -n 9 "${T}/args-clean.txt")" \
   $'sim\n--batch-set\n--max-in-flight\n4\n--capacity-retries\n5\n--wait-for-capacity\n600\n--submit-only\n--format\njson'
eq "  ...146 arguments in all" "$(wc -l < "${T}/args-clean.txt" | tr -d ' ')" "146"
has "announces the batch size" "$(out clean)" "about to submit 135 requests"
has "  ...and the plan's cost" "$(out clean)" "CPU-h on the shared Spot fleet"
has "the batch receipt is klt's output" "$(cat "${PLAN}/batch-receipt.json")" '"stub": true'

# A relative OUTDIR with a trailing slash sends the same list, relative to the fixture dir.
submit relative 999999 plan/
paths relative > "${T}/paths-relative.txt"
sed "s|^${PLAN}/|plan/|" "${T}/paths-clean.txt" > "${T}/paths-clean-relative.txt"
same "relative OUTDIR with a trailing slash: the same paths, relative to it" \
     "${T}/paths-clean-relative.txt" "${T}/paths-relative.txt"

# ---- a saved copy under a nested backup directory is not part of the batch ----------------
mkdir -p "${PLAN}/backup/deep" && cp -r "${PLAN}/ff_bcs_bcs_27C" "${PLAN}/backup/deep/"
submit backup 999999; rc=$?
eq "nested backup: still submits (exit 0)" "${rc}" "0"
same "  ...the argument list is byte-identical to the clean one" "${T}/args-clean.txt" "${T}/args-backup.txt"
hasnt "  ...and names nothing under the backup" "$(cat "${T}/args-backup.txt")" "/backup/"

# ---- the priced request removed, the copy left behind --------------------------------------
mv "${PLAN}/ff_bcs_bcs_27C/request-isf-post79.json" "${T}/parked-1.json"
rm -f "${PLAN}/batch-receipt.json"
submit missing 999999; rc=$?
ne "missing planned request: non-zero exit" "${rc}" "0"
has "  ...naming the missing corner" "$(out missing)" "ff_bcs_bcs_27C/request-isf-post79.json"
has "  ...and that nothing was submitted" "$(out missing)" "nothing submitted"
eq "  ...klt never invoked" "$(calls)" "0"
if [[ ! -e "${PLAN}/batch-receipt.json" ]]; then pass "  ...no batch receipt written"
else fail "a batch receipt was written without invoking klt"; fi

mv "${PLAN}/tt_typ_typ_-40C/request-isf-post79.json" "${T}/parked-2.json"
submit missing2 999999; rc=$?
ne "two missing planned requests: non-zero exit" "${rc}" "0"
has "  ...the first corner named" "$(out missing2)" "ff_bcs_bcs_27C/request-isf-post79.json"
has "  ...the second corner named" "$(out missing2)" "tt_typ_typ_-40C/request-isf-post79.json"
has "  ...both counted" "$(out missing2)" "2 of 135"
eq "  ...klt never invoked" "$(calls)" "0"

mv "${T}/parked-1.json" "${PLAN}/ff_bcs_bcs_27C/request-isf-post79.json"
mv "${T}/parked-2.json" "${PLAN}/tt_typ_typ_-40C/request-isf-post79.json"
submit restored 999999; rc=$?
eq "restored: submits again (exit 0)" "${rc}" "0"
same "  ...with the clean argument list, the backup still in place" "${T}/args-clean.txt" "${T}/args-restored.txt"

# ---- the cost acknowledgement is unchanged --------------------------------------------------
submit noack ""; rc=$?
eq "no acknowledgement: refused (exit 1)" "${rc}" "1"
has "  ...naming what to set" "$(out noack)" "to acknowledge the cost; nothing submitted"
eq "  ...klt never invoked" "$(calls)" "0"
REQ="$(sed -n 's/.*PN_SWEEP_ACK_CPU_H=\([0-9]*\).*/\1/p' "${T}/out-noack.txt" | head -n 1)"
if [[ "${REQ}" =~ ^[0-9]+$ ]] && [[ "${REQ}" -gt 0 ]]; then pass "  ...the required value is the plan's estimate"
else fail "no required acknowledgement in: $(out noack)"; REQ=0; fi
has "  ...the estimate the announcement carries" "$(out clean)" "~${REQ} CPU-h"
submit exact "${REQ}"; rc=$?
eq "acknowledgement equal to the estimate: submitted (exit 0)" "${rc}" "0"
same "  ...with the clean argument list" "${T}/args-clean.txt" "${T}/args-exact.txt"
submit short "$((REQ - 1))"; rc=$?
eq "one CPU-h short: refused (exit 1)" "${rc}" "1"
eq "  ...klt never invoked" "$(calls)" "0"

# A bare assignment-shaped OUTDIR must still read the plan and charge its full cost.
mv "${PLAN}" "${T}/nper=9"
submit assignment "${REQ}" nper=9 < /dev/null; rc=$?
eq "assignment-shaped OUTDIR submits" "${rc}" "0"
has "  ...announces the same count and cost" "$(out assignment)" "135 requests, ~${REQ} CPU-h"
sed 's|^plan/|nper=9/|' "${T}/paths-clean-relative.txt" > "${T}/expected-assignment.txt"
paths assignment > "${T}/paths-assignment.txt"
same "  ...sends every planned path in order" "${T}/expected-assignment.txt" "${T}/paths-assignment.txt"

# Emit one valid path, then fail. No partial list may reach klt.
cat > "${BIN}/sort" <<'STUB'
#!/usr/bin/env bash
sed -n '1p'
exit 1
STUB
chmod +x "${BIN}/sort"
rm -f "${T}/nper=9/batch-receipt.json"
submit partial "${REQ}" ./nper=9; rc=$?
ne "partial request list: non-zero exit" "${rc}" "0"
eq "  ...klt never invoked" "$(calls)" "0"
if [[ -e "${T}/nper=9/batch-receipt.json" ]]; then fail "partial request list wrote a batch receipt"
else pass "  ...no batch receipt written"; fi

echo "${fails} failure(s)"
[[ ${fails} -eq 0 ]] || exit 1
echo "all cases passed"
