#!/usr/bin/env bash
# PDK-free, simulator-free checks of the DR-009 stage-3 inputs (issues #595, #628).
# Renders decks and requests; runs nothing. Needs bash, awk, git and python3.
#
# Covers:
#   * supply-stage3/gen.sh regenerates every stage-3 tuning input byte-identically and leaves every stage-1 and
#     stage-2 input it regenerates on the way byte-identical (the varactor cards, the bodies, the requests)
#   * every stage-2 and stage-3 tuning request uses the declared Vctrl axis in order
#   * both generators reject invalid Vctrl axes before changing any of the eight requests
#   * each preflight keeps its own four reports and stops at a failed request
#   * every stage-3 tuning deck (four requests, two bodies) and every stage-3 ladder deck (58, at -40, 27 and
#     125 C) carries the sanctioned varactor overlay: check_decks.py passes, 32 varactors on svar_loc, the dsubw
#     card is the line sim/tools/svaricap_overlay.py prints, at all three temperatures
#   * svar_overlay.spice is stage 2's svar_rd125.spice with that one line replaced; each stage-3 body is stage
#     2's _rd125 body with its include renamed, and stage 2's PDK body with the include and the instance names
#   * the ladder generator's stage-1/2 path reproduces the committed 41 decks, 9 requests, manifest and
#     model-inputs byte for byte; its --stage3 path writes 58 ladders, all 'overlay', and refuses used directories
#   * check_decks.py's negative controls: the stage-3 _rd125 body and the stage-3 non-hot body as they were
#     before #628, a tnom override kept beside vj = 0.3357, vj = 0.1 on its own, one varactor left on the PDK
#     subckt, an overlay include that is not staged, a card that is neither
# Usage: tests/test_supply_stage3.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/.." && pwd)"
SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${SIM_DIR}/.." && pwd)"
KLT_SIM="$(cd "${EXPERIMENT_DIR}/klt-sim" && pwd)"
S3="${KLT_SIM}/supply-stage3"
S2="${KLT_SIM}/supply-stage2-post79"
MD="${KLT_SIM}/margin-decks"
unset PDK_ROOT PDK SG13G2_NGSPICE_MODELS SG13G2_OSDI_DIR OPENVAF_OSDI OSDI_DIR

W="$(mktemp -d)"; trap 'rm -rf "${W}"' EXIT
FAIL=0
check() { if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1 (got '$2', want '$3')"; FAIL=1; fi; }
CHECK="python3 -I ${S3}/check_decks.py"
# stage-1's gen.sh (run by stage 2's, run by stage 3's) resolves the repository root with git; a grading-fixture
# copy of the tracked tree is not a git work tree
git -C "${REPO_ROOT}" rev-parse --show-toplevel >/dev/null 2>&1 || git -C "${REPO_ROOT}" init -q

# ---------------------------------------------- 1. gen.sh: reproducible, and stage 1/2 untouched
sum12() { (cd "${KLT_SIM}" && find supply-stage2-post79 pvt-grid-hot125-rd remeasure-nonhot-post79 hot-startup-trace \
    -maxdepth 1 -type f \( -name '*.spice' -o -name '*.json' \) | LC_ALL=C sort | xargs sha256sum); }
sum12 > "${W}/s12.before"
mkdir -p "${W}/before"
(cd "${S3}" && cp svar_overlay.spice sg13g2_inductor_em.spice vco_core_body_rail*.spice request-stage3-*.json "${W}/before/")
"${S3}/gen.sh" > "${W}/gen.out" 2>&1
check "gen.sh exit 0" "$?" "0"
check "gen.sh reports the overlay file, both bodies and 2520 units" "$(grep -c '^wrote svar_overlay.spice, 2 bodies .* (2520 units)$' "${W}/gen.out")" "1"
same=0
for f in "${W}"/before/*; do cmp -s "${f}" "${S3}/$(basename "${f}")" && same=$((same + 1)); done
check "gen.sh regenerates every stage-3 input byte-identically" "${same}" "$(ls "${W}/before" | wc -l | tr -d ' ')"
sum12 > "${W}/s12.after"
if cmp -s "${W}/s12.before" "${W}/s12.after"; then echo "PASS gen.sh leaves every stage-1 and stage-2 varactor, body and request byte-identical"
else echo "FAIL gen.sh leaves every stage-1 and stage-2 varactor, body and request byte-identical: $(diff "${W}/s12.before" "${W}/s12.after" | head -4)"; FAIL=1; fi
# shellcheck source=../supply_stage2.sh
source "${EXPERIMENT_DIR}/supply_stage2.sh"
check_axis() {
  local label=$1
  shift
  check "all eight tuning requests use the declared Vctrl axis in order (${label})" "$(python3 -I - "$@" <<'PY'
import json, sys
expected = [float(v) for v in sys.argv[1].split()]
for path in sys.argv[2:]:
    with open(path) as f:
        assert json.load(f)["corners"]["supply_v"]["vct"] == expected, path
print(len(sys.argv[2:]))
PY
)" "8"
}
check_axis committed "${S2_VCTRL_LIST}" "${S2}"/request-stage2-*.json "${S3}"/request-stage3-*.json

# Change the declaration only in a scratch tree. Stage 3 normally runs stage 2 first, so also
# call its Python generator directly to exercise its own check when stage 2 would stop the chain.
scratch="${W}/axis"
mkdir -p "${scratch}" || exit 1
(
  cd "${REPO_ROOT}" || exit 1
  cp --parents design/vco.spice sim/inductor-model/sg13g2_inductor_em.spice sim/tools/svaricap_overlay.py \
    sim/oscillator-core/osc_bench.sh sim/oscillator-core/klt-sim/supply_grid.py \
    sim/oscillator-core/yield/evidence-s0-ngspice47-regression/local-repro/plain-body-ngspice46-pass.log \
    sim/oscillator-core/klt-sim/remeasure-nonhot-post79/*.{spice,json} \
    sim/oscillator-core/klt-sim/hot-startup-trace/{svar-rd.spice,request-rd.json} \
    sim/oscillator-core/klt-sim/{pvt-grid-hot125-rd,supply-stage2-post79,supply-stage3}/{gen.sh,*.py,*.spice,*.json} "${scratch}"
) || exit 1
git -C "${scratch}" init -q || exit 1
core="${scratch}/sim/oscillator-core"
stage3="${core}/klt-sim/supply-stage3"
requests=("${core}"/klt-sim/supply-stage*/request-stage*.json)
set_axis() {
  {
    cat "${EXPERIMENT_DIR}/supply_stage2.sh" &&
      printf '\nS2_VCTRL_LIST=%q\n' "$1"
  } > "${core}/supply_stage2.sh" || exit 1
}
read -r -a volts <<< "${S2_VCTRL_LIST//$'\n'/ }"
printf -v reordered '%s\n%s' "${volts[*]:1}" "${volts[0]}"
set_axis "${reordered}"
"${stage3}/gen.sh" > "${W}/axis.out" 2>&1
check "gen.sh accepts a reordered, multiline Vctrl axis" "$?" "0"
check_axis reordered "${reordered}" "${requests[@]}"
sha256sum "${requests[@]}" > "${W}/requests.before" || exit 1

check_refusal() {
  local label=$1
  shift
  "$@" > "${W}/axis.out" 2>&1
  check "${label} refuses the axis" "$? $(grep -c 'S2_VCTRL_LIST' "${W}/axis.out")" "1 1"
  sha256sum --check --status "${W}/requests.before"
  check "${label} preserves all eight requests byte-identically" "$?" "0"
}
reject_axis() {
  set_axis "$2"
  check_refusal "gen.sh with $1" "${stage3}/gen.sh"
  check_refusal "stage 3 alone with $1" python3 -I "${stage3}/gen_requests.py"
}
reject_axis "a duplicate voltage" "${volts[0]} 0.3 0.30 ${volts[*]:3}"
reject_axis "an overflowing voltage" "${volts[*]:0:2} 1e309 ${volts[*]:3}"
reject_axis "NaN" "${volts[*]:0:2} NaN ${volts[*]:3}"
reject_axis "non-numeric text" "${volts[*]:0:2} bad ${volts[*]:3}"
reject_axis "nine voltages" "${volts[*]:0:9}"
reject_axis "eleven voltages" "${volts[*]} 3.4"
reject_axis "an underscored voltage" "${volts[*]:0:2} 0.3_5 ${volts[*]:3}"

stale=0
for f in "${S3}"/*.spice "${S3}"/request-*.json; do [[ "$(basename "${f}")" == *rd125* ]] && stale=$((stale + 1)); done
check "no rd125-named input is left beside the stage-3 requests" "${stale}" "0"

# Two operators finish their dry runs before either inspects the reports.
mkdir -p "$W/bin"
cat > "$W/bin/uvx" <<'SH'
#!/usr/bin/env bash
set -eu
request=$5
[[ "$*" == "--from klayout-tools==$TEST_PIN klt sim $request --backend batch --dry-run --max-units-per-job 55 --format json" ]] || exit 2
echo "$request" >> "$CALLS"
[[ "$request" != "$FAIL_REQUEST" ]] || exit 23
printf '{"ngspice_version":%s}\n' "$ENGINE"
SH
chmod +x "$W/bin/uvx"
preflight() {
  PATH="$W/bin:$PATH" TMPDIR="$W" TEST_PIN="$(cat "$REPO_ROOT/.github/klt-version")" \
    CALLS="$W/calls" ENGINE="$1" FAIL_REQUEST="${2:-}" "$S3/preflight.sh"
}
first=$(preflight '"47"') || exit 1
second=$(preflight null) || exit 1
for request in "$S3"/request-stage3-*.json; do
  name=${request##*/}
  check "first preflight retained $name" "$(cat "$first/$name")" '{"ngspice_version":"47"}'
  check "second preflight retained $name" "$(cat "$second/$name")" '{"ngspice_version":null}'
done
: > "$W/calls"
preflight null request-stage3-rail2p970-hot125.json > "$W/result" 2> "$W/error"
check "failed dry run returns its exit code" "$?" "23"
check "failed preflight publishes no completed directory" "$(cat "$W/result")" ""
check "preflight stops at the failed request" "$(cat "$W/calls")" \
  $'request-stage3-rail2p970-tneg40p27.json\nrequest-stage3-rail2p970-hot125.json'

# ------------------------------------------- 2. the tuning decks carry the overlay, nothing else
${CHECK} "${S3}"/request-stage3-*.json > "${W}/tuning.out"
check "check_decks.py passes the four stage-3 tuning requests" "$?" "0"
check "four tuning decks, each with 32 varactors on svar_loc" "$(grep -c '^PASS .* (32 on svar_loc)$' "${W}/tuning.out")" "4"
ov="$(python3 -I - "${SIM_DIR}/tools/svaricap_overlay.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("svaricap_overlay", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(module.overlaid_card())
PY
)"
card="$(grep '^\.model dsubw d ' "${S3}/svar_overlay.spice")"
check "svar_overlay.spice's one dsubw card is the line svaricap_overlay.py prints" "${card}" "${ov}"
check "the card has vj = 0.3357" "$(grep -c ' vj = 0.3357 m = 0.1052 ' <<< "${card}")" "1"
check "no tnom override and no vj = 0.1 anywhere in the file" "$(grep -c 'tnom\|vj = 0\.1' "${S3}/svar_overlay.spice")" "0"
check "svar_overlay.spice is stage 2's svar_rd125.spice with one line replaced" "$(diff "${S2}/svar_rd125.spice" "${S3}/svar_overlay.spice" | grep -c '^[<>]')" "2"
check "the replaced line is the dsubw card (line 56)" "$(diff "${S2}/svar_rd125.spice" "${S3}/svar_overlay.spice" | head -1)" "56c56"
for r in 2p970 3p630; do
  b="${S3}/vco_core_body_rail${r}.spice"
  check "rail ${r}: 32 varactors on svar_loc" "$(grep -c ' svar_loc ' "${b}")" "32"
  check "rail ${r}: none left on the PDK subckt" "$(grep -c 'sg13_hv_svaricap' "${b}")" "0"
  check "rail ${r}: the overlay is included, the old card is not" "$(grep -c '^\.include svar_overlay.spice$\|svar_rd125' "${b}")" "1"
  check "rail ${r}: differs from stage 2's _rd125 body by the include line alone" "$(diff "${S2}/vco_core_body_rail${r}_rd125.spice" "${b}" | grep -c '^[<>]')" "2"
  check "rail ${r}: differs from stage 2's PDK body by the include and the 32 instance names" "$(diff "${S2}/vco_core_body_rail${r}.spice" "${b}" | grep -c '^[<>]')" "65"
done
check "the requests: name, body, corners x Vctrl x temperatures, and their total" "$(python3 -I - "${S3}" <<'PY'
import glob, json, os, sys
total = 0
for path in sorted(glob.glob(os.path.join(sys.argv[1], "request-stage3-*.json"))):
    req = json.load(open(path))
    corners, vct, temps = (req["corners"][k] for k in ("process", "supply_v", "temperature_c"))
    assert req["engine_version"] == "47" and req["options"]["nodeset"]
    assert req["analysis"] == {"kind": "tran", "args": "1p 10n 0 2p"} and len(vct["vct"]) == 10
    total += len(corners) * len(vct["vct"]) * len(temps)
    print(os.path.basename(path), req["netlist"], "%d x %d x %s" % (len(corners), len(vct["vct"]), temps))
print(total)
PY
)" "request-stage3-rail2p970-hot125.json vco_core_body_rail2p970.spice 42 x 10 x [125]
request-stage3-rail2p970-tneg40p27.json vco_core_body_rail2p970.spice 42 x 10 x [-40, 27]
request-stage3-rail3p630-hot125.json vco_core_body_rail3p630.spice 42 x 10 x [125]
request-stage3-rail3p630-tneg40p27.json vco_core_body_rail3p630.spice 42 x 10 x [-40, 27]
2520"

check "the requests: the base measurements unchanged, plus the tail extrema row 7 compliance needs (issue #634)" "$(python3 -I - "${S3}" "${KLT_SIM}/remeasure-nonhot-post79/request-remeasure-nonhot-post79.json" <<'PY'
import glob, json, os, sys
base = json.load(open(sys.argv[2]))["measurements"]
want = base + [{"name": "vtail_%s" % k, "unit": "V",
                "spice": ".meas tran vtail_%s %s v(tail) FROM=5n TO=10n" % (k, k.upper())} for k in ("min", "max")]
paths = glob.glob(os.path.join(sys.argv[1], "request-stage3-*.json"))
print(len(paths), sum(json.load(open(p))["measurements"] == want for p in paths))
PY
)" "4 4"

# ------------------------------------------------------- 3. the stage-3 ladder decks likewise
ID="issue-628-fixture"
DECKS="${W}/s3/netlist-snapshots/${ID}"
REQS="${W}/s3/klt-sim/margin-decks"
python3 -I "${MD}/gen_decks.py" --stage3 --record-id "${ID}" --decks "${DECKS}" --requests "${REQS}" > "${W}/s3.out" 2>&1
check "gen_decks.py --stage3 exit 0" "$?" "0"
check "58 stage-3 ladders written (66 off-nominal less the 8 measured in stage 2)" "$(ls "${DECKS}"/mg_*.spice | wc -l | tr -d ' ')" "58"
check "model-inputs: the inductor and the overlay, no rd125 card" "$(cd "${DECKS}/model-inputs" && ls | tr '\n' ' ')" "sg13g2_inductor_em.spice svar_overlay.spice "
if cmp -s "${DECKS}/model-inputs/svar_overlay.spice" "${S3}/svar_overlay.spice"; then echo "PASS the staged overlay is stage 3's own file"
else echo "FAIL the staged overlay is stage 3's own file"; FAIL=1; fi
${CHECK} "${REQS}"/request-margin-*.request.json > "${W}/ladders.out"
check "check_decks.py passes all stage-3 ladder requests" "$?" "0"
check "every stage-3 ladder carries 32 varactors on svar_loc" "$(grep -c '^PASS .* (32 on svar_loc)$' "${W}/ladders.out")" "58"
check "every stage-3 ladder includes the overlay; none names the PDK subckt or the old card" "$(grep -l '^\.include model-inputs/svar_overlay.spice$' "${DECKS}"/mg_*.spice | wc -l | tr -d ' ') $(grep -l 'sg13_hv_svaricap\|svar_rd125\|vj = 0\.1\|tnom' "${DECKS}"/mg_*.spice | wc -l | tr -d ' ')" "58 0"
for t in -40 27 125; do
  check "stage-3 ladders at ${t} C" "$(grep -l "^\.temp ${t}\$" "${DECKS}"/mg_*.spice | wc -l | tr -d ' ')" "$([[ ${t} == 27 ]] && echo 2 || echo 28)"
done
check "stage-3 manifest: rows, and rows that are not (stage3, overlay)" "$(awk -F'\t' 'NR > 1 { n++; if ($1 != "stage3" || $9 != "overlay") bad++ } END { print n + 0, bad + 0 }' "${REQS}/manifest.tsv")" "58 0"
check "with the 8 stage-2 ladders the off-nominal set is 66 distinct points" "$(awk -F'\t' 'FNR > 1 && $8 != "3.3" { print $4, $5, $6, $7, $8 }' "${MD}/manifest.tsv" "${REQS}/manifest.tsv" | sort | uniq -c | awk '{ n++; if ($1 != 1) dup++ } END { print n + 0, dup + 0 }')" "66 0"
check "12 ladder requests at 5 decks per request" "$(ls "${REQS}"/request-margin-*.request.json | wc -l | tr -d ' ')" "12"
python3 -I "${MD}/gen_decks.py" --stage3 --record-id "${ID}" --decks "${DECKS}" --requests "${REQS}" > "${W}/s3b.out" 2>&1
check "gen_decks.py --stage3 refuses directories that are not fresh" "$? $(grep -c 'stage 3 needs fresh deck and request directories' "${W}/s3b.out")" "1 1"

# --------------------- 4. the stage-1/2 ladder path reproduces the committed decks, requests and manifest
CID="20261206-204103-682295e6-pvt-grid-closeout"
CDECKS="${W}/s12/netlist-snapshots/${CID}"
CREQS="${W}/s12/klt-sim/margin-decks"
python3 -I "${MD}/gen_decks.py" --record-id "${CID}" --decks "${CDECKS}" --requests "${CREQS}" > /dev/null 2>&1
check "stage-1/2 gen_decks.py exit 0" "$?" "0"
if cmp -s "${CREQS}/manifest.tsv" "${MD}/manifest.tsv"; then echo "PASS stage-1/2 manifest.tsv reproduced byte for byte"
else echo "FAIL stage-1/2 manifest.tsv reproduced byte for byte"; FAIL=1; fi
check "stage-1/2 requests reproduced byte for byte (9 of 9)" "$(for f in "${CREQS}"/request-margin-*.request.json; do cmp -s "${f}" "${MD}/$(basename "${f}")" && echo ok; done | wc -l | tr -d ' ')" "9"
check "stage-1/2 requests: same file list" "$(ls "${CREQS}" | LC_ALL=C sort | tr '\n' ' ')" "$(cd "${MD}" && ls request-margin-*.request.json manifest.tsv | LC_ALL=C sort | tr '\n' ' ')"
check "stage-1/2 decks and model-inputs reproduced byte for byte" "$(for f in "${CDECKS}"/*.spice "${CDECKS}"/model-inputs/*; do cmp -s "${f}" "${EXPERIMENT_DIR}/netlist-snapshots/${CID}/${f#"${CDECKS}/"}" && echo ok; done | wc -l | tr -d ' ')" "43"
check "the generator wrote exactly those 43 files" "$(find "${CDECKS}" -type f | wc -l | tr -d ' ')" "43"
check "the committed stage-1/2 decks still name the cards their manifest records" "$(grep -l 'svar_rd125' "${CDECKS}"/mg_*.spice | wc -l | tr -d ' ') $(grep -l 'sg13_hv_svaricap' "${CDECKS}"/mg_*.spice | wc -l | tr -d ' ')" "$(awk -F'\t' 'NR > 1 && $9 == "rd125"' "${MD}/manifest.tsv" | wc -l | tr -d ' ') $(awk -F'\t' 'NR > 1 && $9 == "pdk"' "${MD}/manifest.tsv" | wc -l | tr -d ' ')"
${CHECK} "${CREQS}"/request-margin-*.request.json > "${W}/s12decks.out"
check "check_decks.py refuses the stage-1/2 decks: they are not on the overlay" "$? $(grep -c '^FAIL ' "${W}/s12decks.out")" "1 41"

# ---------------------------------------------------------------------- 5. negative controls
N="${W}/neg"; mkdir -p "${N}"
cp "${S2}/sg13g2_inductor_em.spice" "${S2}/svar_rd125.spice" "${S2}/vco_core_body_rail2p970_rd125.spice" \
   "${S2}/vco_core_body_rail2p970.spice" "${S3}/svar_overlay.spice" "${N}/"
cp "${S3}/vco_core_body_rail2p970.spice" "${N}/new.spice"
# before #628, supply-stage3/ held byte copies of stage 2's bodies: these two are the stage-3 bodies it submitted
check "control a is the stage-3 _rd125 body as it was before #628" "$(sha256sum "${N}/vco_core_body_rail2p970_rd125.spice" | cut -d' ' -f1)" "d5e2dda8c2799f52c659313e037c4feb920ec50a84f80edacb87979aa25fde93"
check "control b is the stage-3 non-hot body as it was before #628" "$(sha256sum "${N}/vco_core_body_rail2p970.spice" | cut -d' ' -f1)" "c83c32e6c1f4a4be6bd7e35a6eccd71381b751a782ce97a307977da62a32475c"
${CHECK} "${N}/new.spice" > "${W}/pos.out"
check "positive control: today's stage-3 body passes, 32 on svar_loc" "$? $(grep -c '^PASS .* (32 on svar_loc)$' "${W}/pos.out")" "0 1"
# c: vj = 0.3357 but tnom kept; d: vj = 0.1 on its own; g: a card that is neither (each a hand edit of the overlay file)
sed 's/^\.model dsubw d is/.model dsubw d tnom = 125 is/' "${N}/svar_overlay.spice" > "${N}/c.spice"
sed 's/vj = 0.3357/vj = 0.1/' "${N}/svar_overlay.spice" > "${N}/d.spice"
sed 's/vj = 0.3357/vj = 0.2/' "${N}/svar_overlay.spice" > "${N}/g.spice"
for v in c d g; do sed "s/svar_overlay.spice/${v}.spice/" "${N}/new.spice" > "${N}/${v}_body.spice"; done
# e: 31 on svar_loc, one left on the PDK subckt; f: the overlay include names a file that is not staged
sed '0,/ svar_loc /s// sg13_hv_svaricap /' "${N}/new.spice" > "${N}/e.spice"
sed 's/svar_overlay.spice/svar_gone.spice/' "${N}/new.spice" > "${N}/f.spice"
expect_fail() { # <label> <deck> <text the FAIL line must carry>
  ${CHECK} "${2}" > "${W}/neg.out"
  check "negative control ${1}: fails, naming the reason" "$? $(grep -cF -- "${3}" "${W}/neg.out")" "1 1"
}
expect_fail "a (the pre-#628 _rd125 body)" "${N}/vco_core_body_rail2p970_rd125.spice" "dsubw card carries vj = 0.1 and a tnom override"
expect_fail "b (the pre-#628 non-hot body)" "${N}/vco_core_body_rail2p970.spice" "32 line(s) name sg13_hv_svaricap, which reads the stock card from \$PDK_ROOT"
expect_fail "c (tnom kept beside vj = 0.3357)" "${N}/c_body.spice" "dsubw card carries a tnom override"
expect_fail "d (vj = 0.1 on its own)" "${N}/d_body.spice" "dsubw card carries vj = 0.1"
expect_fail "e (one varactor left on the PDK subckt)" "${N}/e.spice" "1 line(s) name sg13_hv_svaricap"
expect_fail "f (overlay not staged with the deck)" "${N}/f.spice" "svar_gone.spice: not staged with the deck"
expect_fail "g (a card that is neither)" "${N}/g_body.spice" "dsubw card is not the overlay card"
exit "${FAIL}"
