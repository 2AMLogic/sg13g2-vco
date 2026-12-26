#!/usr/bin/env bash
# Simulator-free, PDK-free fixture for the deck-local varactor of the phase-noise fleet
# requests (issue #629): gen_isf_request.py --varactor stock|overlay, --nodeset, --save-vdiff,
# --only and the one-corner --noise, and run_pn_sweep.sh's PN_SWEEP_VARACTOR passthrough.
# The library is a fixture with the v0.3.0 subcircuit's SHAPE and its dsubw card text, pinned
# by --svaricap-spec; no PDK install is read. Prints PASS/FAIL lines.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM_DIR="$(cd "${HERE}/../.." && pwd)"
GEN="${SIM_DIR}/phase-noise/klt-sim/gen_isf_request.py"
SWEEP="${SIM_DIR}/phase-noise/run_pn_sweep.sh"
OVERLAY="${SIM_DIR}/tools/svaricap_overlay.py"
NODESET="${SIM_DIR}/oscillator-core/klt-sim/pvt-grid-hot125-rd/gen_nodeset.py"

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fails=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; fails=$((fails + 1)); }
has() { if grep -q -- "$3" <<<"$2"; then pass "$1"; else fail "$1: no '$3' in: $(head -c 300 <<<"$2")"; fi; }
hasnt() { if grep -q -- "$3" <<<"$2"; then fail "$1: unexpected '$3'"; else pass "$1"; fi; }
eq() { if [[ "$2" == "$3" ]]; then pass "$1"; else fail "$1: got '$2', want '$3'"; fi; }
same() { if cmp -s "$2" "$3"; then pass "$1"; else fail "$1: $(basename "$2") differs from $(basename "$3")"; fi; }
count() { # count <name> <file> <fixed string> <want>
  eq "$1" "$(grep -c -F -- "$3" "$2")" "$4"; }
absent() { if [[ ! -e "$2" ]]; then pass "$1"; else fail "$1: $2 exists"; fi; }
GEN_ENV=()   # extra `env` arguments for the next gen calls (e.g. -u PDK_ROOT: no PDK install)
gen() { # gen <label> [generator args...]: runs the generator from an unrelated cwd; sets OUT
  local label="$1"; shift
  OUT="${T}/${label}"
  (cd "${T}" && env ${GEN_ENV[@]+"${GEN_ENV[@]}"} python3 "${GEN}" "$@") > "${T}/gen-${label}.out" 2>&1
}
refused() { # refused <name> <rc> <label> <needle>: non-zero exit with the diagnostic, nothing written
  if [[ "$2" -ne 0 ]] && grep -q -- "$4" "${T}/gen-$3.out"; then pass "$1"
  else fail "$1: rc=$2, output: $(head -c 300 "${T}/gen-$3.out")"; fi
  if [[ ! -d "${OUT}" ]]; then pass "  ...wrote no directory"; return; fi
  local f
  for f in "${OUT}"/*; do [[ -e "${f}" ]] || continue; fail "  ...wrote $(basename "${f}")"; done
  fail "  ...left the directory ${OUT#"${T}/"} behind"
}

# ---- the fixture library: the v0.3.0 shape, the v0.3.0 card, pinned by its own digest -------
CARD=".model dsubw d is = 2.45E-17 jsw = 5.959E-10 n = 4 ns = 1.029 cjo = 1.444E-15 vj = 0.1 m = 0.1052 cjp = 1.117E-09 php = 0.457 mjsw = 0.2595 fc = 0.95 cta = 1E-06"
LIBDIR="${T}/pdk/ihp-sg13g2/libs.tech/ngspice/models"; mkdir -p "${LIBDIR}"
mkspec() { # mkspec <lib> <spec>
  python3 - "$1" "$2" <<'PY'
import hashlib, json, sys
json.dump({"sg13g2_svaricaphv_mod.lib": hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()},
          open(sys.argv[2], "w"))
PY
}
LIB="${LIBDIR}/sg13g2_svaricaphv_mod.lib"
cat > "${LIB}" <<SPICE
* fixture: not the PDK. The v0.3.0 sg13_hv_svaricap subcircuit's shape (two OSDI core
* instances, the dsubw well diode and its card, the mosvar model), pinned by --svaricap-spec.
.subckt sg13_hv_svaricap G1 W G2 bn
.params l=600e-9 w=3e-6 Nx=1 Ny=1
nmvcap1 G1 bi1 W0 sg13_hv_svaricap l = l w = w m = 'Nx*Ny' dta = trise
nmvcap2 G2 bi2 W0 sg13_hv_svaricap l = l w = w m = 'Nx*Ny' dta = trise
dsubw W1 W dsubw off area = 'Nx*l' pj = '2*Nx*l'
rsubw W1 bn r = 1
${CARD}
.model sg13_hv_svaricap mosvar
+ level = 1000
+ toxo = 'toxo*sg13g2_hv_svaricap_toxo'
.ends sg13_hv_svaricap
SPICE
SPEC="${T}/spec.json"; mkspec "${LIB}" "${SPEC}"
PAIR=(--svaricap-lib "${LIB}" --svaricap-spec "${SPEC}")
sha_of() { sha256sum "$1" | cut -d' ' -f1; }
units_csv() { # units_csv <file>: every process at 27 C, tt_typ_typ also at 125 C (4.1 GHz)
  { echo "process,temp_C,vct_V,status,f_osc_GHz_from_10_periods"
    for m in tt ss ff sf fs; do for c in typ bcs wcs; do for h in typ bcs wcs; do
      echo "${m}_${c}_${h},27,1.65,pass,4.2"; done; done; done
    echo "tt_typ_typ,125,1.65,pass,4.1"; } > "$1"
}

# ---- the pair: stock and overlay differ in the dsubw card and in nothing else ----------------
gen ovl "${T}/ovl" --f0 4.1e9 --process tt_typ_typ --temp 125 --nper 9 --varactor overlay "${PAIR[@]}"; rc=$?
eq "overlay deck generated" "${rc}" 0
gen stk "${T}/stk" --f0 4.1e9 --process tt_typ_typ --temp 125 --nper 9 --varactor stock "${PAIR[@]}"; rc=$?
eq "stock deck generated" "${rc}" 0
n_diff="$(diff "${T}/stk/svar_deck.spice" "${T}/ovl/svar_deck.spice" | grep -c '^[<>]')"
eq "the pair's deck-local varactor differs in exactly one line" "${n_diff}" 2
diff "${T}/stk/svar_deck.spice" "${T}/ovl/svar_deck.spice" | grep '^<' | grep -q -F 'vj = 0.1 m = 0.1052' \
  && pass "  ...the stock line is the v0.3.0 card (vj = 0.1)" || fail "  ...stock line is not the v0.3.0 card"
diff "${T}/stk/svar_deck.spice" "${T}/ovl/svar_deck.spice" | grep '^>' | grep -q -F 'vj = 0.3357 m = 0.1052' \
  && pass "  ...the overlay line is the sanctioned card (vj = 0.3357)" || fail "  ...overlay line is not the sanctioned card"
card="$(python3 -I "${OVERLAY}" card)"
has "the overlay card is byte-for-byte sim/tools/svaricap_overlay.py's overlaid card" "$(cat "${T}/ovl/svar_deck.spice")" "${card}"
hasnt "the overlay deck no longer carries vj = 0.1" "$(grep -v '^\*' "${T}/ovl/svar_deck.spice")" "vj = 0.1 "
has "the stock deck keeps vj = 0.1" "$(cat "${T}/stk/svar_deck.spice")" "${CARD}"
same "the pair's request is the same file" "${T}/stk/request-isf-post79.json" "${T}/ovl/request-isf-post79.json"
same "the pair's ISF body is the same file" "${T}/stk/vco_isf_body.spice" "${T}/ovl/vco_isf_body.spice"

# ---- what the deck-local copy is ---------------------------------------------------------------
D="${T}/ovl/svar_deck.spice"; B="${T}/ovl/vco_isf_body.spice"
has "subcircuit defined under the deck-local name" "$(cat "${D}")" ".subckt svar_deck G1 W G2 bn"
has "...and closed under it" "$(cat "${D}")" ".ends svar_deck"
count "mosvar model renamed in its definition" "${D}" ".model svar_deck_mod mosvar" 1
count "both OSDI core instances on the renamed model" "${D}" "W0 svar_deck_mod l = l" 2
hasnt "no reference to the PDK subcircuit or model name outside the header" "$(grep -v '^\*' "${D}")" "sg13_hv_svaricap"
has "the body includes the deck-local copy" "$(cat "${B}")" ".include svar_deck.spice"
eq "the include follows the inductor model's" "$(sed -n '2p' "${B}")" ".include svar_deck.spice"
count "all 32 varactor instances retargeted" "${B}" " svar_deck w=3.74e-6" 32
hasnt "no instance left on the PDK subcircuit" "$(grep '^XCV' "${B}")" "sg13_hv_svaricap"
CORE="${SIM_DIR}/oscillator-core/klt-sim/elaborate-post79/vco_core_body.spice"
eq "the body's device section is the PDK body with the include added and nothing else changed" \
   "$(grep -v '^\.include svar_deck.spice$' "${B}" | head -n "$(wc -l < "${CORE}")")" \
   "$(sed 's/ sg13_hv_svaricap / svar_deck /g' "${CORE}")"

# ---- provenance --------------------------------------------------------------------------------
P="${T}/ovl/varactor-provenance.json"
python3 - "${P}" "${LIB}" "${D}" "${SPEC}" "${T}/stk/svar_deck.spice" <<'PY' && pass "provenance names the digests and the upstream fix" \
  || fail "provenance names the digests and the upstream fix"
import hashlib, json, sys
p, lib, deck, spec, stock = sys.argv[1:]
d = json.load(open(p)); s = json.load(open(spec))
sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
up = {"issue": "IHP-GmbH/IHP-Open-PDK#1098", "pull_request": "IHP-GmbH/IHP-Open-PDK#1102",
      "merge_commit": "0243d867c6b7493526b141d2e4d74afa027e5b8e"}
ok = (d["schema"] == "sg13g2-vco/model-overlay/1" and d["overlay"] == "svaricap-dsubw-vj"
      and d["upstream_issue"] == up["issue"] and d["upstream_pull_request"] == up["pull_request"]
      and d["upstream_merge_commit"] == up["merge_commit"]
      and d["files"][0]["name"] == "sg13g2_svaricaphv_mod.lib"
      and d["files"][0]["original_sha256"] == s["sg13g2_svaricaphv_mod.lib"] == sha(lib)
      and len(d["files"][0]["overlaid_sha256"]) == 64 and d["files"][0]["overlaid_sha256"] != sha(lib)
      and d["varactor"]["variant"] == "overlay" and d["varactor"]["deck_sha256"] == sha(deck)
      and d["varactor"]["subckt"] == "svar_deck" and d["varactor"]["mosvar_model"] == "svar_deck_mod")
sys.exit(0 if ok else 1)
PY
eq "the stock provenance records the stock variant" \
   "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['varactor']['variant'], json.load(open(sys.argv[1]))['files'][0]['original_sha256'] == sys.argv[2])" \
     "${T}/stk/varactor-provenance.json" "$(sha_of "${LIB}")")" "stock True"
eq "the stock provenance's overlaid digest equals the overlay's" \
   "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['files'][0]['overlaid_sha256'] == json.load(open(sys.argv[2]))['files'][0]['overlaid_sha256'])" \
     "${T}/stk/varactor-provenance.json" "${P}")" "True"

# ---- the default is unchanged: the PDK's own subcircuit, no deck-local file --------------------
gen dflt "${T}/dflt" --f0 4.1e9 --process tt_typ_typ --temp 125 --nper 9; rc=$?
eq "default deck generated" "${rc}" 0
absent "default writes no deck-local varactor" "${T}/dflt/svar_deck.spice"
absent "default writes no provenance file" "${T}/dflt/varactor-provenance.json"
count "default body keeps its 32 instances on the PDK subcircuit" "${T}/dflt/vco_isf_body.spice" " sg13_hv_svaricap w=3.74e-6" 32
hasnt "default body has no deck-local include" "$(cat "${T}/dflt/vco_isf_body.spice")" "svar_deck"
eq "  ...and its impulse section is the stock deck's, unchanged" "$(sed '1,/^\.ic /d' "${B}")" \
   "$(sed '1,/^\.ic /d' "${T}/dflt/vco_isf_body.spice")"
same "the request does not depend on the varactor (default == overlay)" "${T}/dflt/request-isf-post79.json" "${T}/ovl/request-isf-post79.json"
gen env "${T}/env" --f0 4.1e9 --process tt_typ_typ --temp 125 --nper 9 --varactor overlay --svaricap-lib "${LIB}" --svaricap-spec "${SPEC}"
same "PDK_ROOT unset: --svaricap-lib alone is enough" "${T}/env/svar_deck.spice" "${T}/ovl/svar_deck.spice"

# ---- refusals: fail closed, before any deck is written -----------------------------------------
gen badspec "${T}/badspec" --f0 4.1e9 --varactor overlay --svaricap-lib "${LIB}" --svaricap-spec /dev/null; rc=$?
refused "a library that is not a readable pin is refused" "${rc}" badspec "no deck written"
printf '%s\n' '{"sg13g2_svaricaphv_mod.lib": "0000000000000000000000000000000000000000000000000000000000000000"}' > "${T}/zero.json"
gen wrongdigest "${T}/wrongdigest" --f0 4.1e9 --varactor stock --svaricap-lib "${LIB}" --svaricap-spec "${T}/zero.json"; rc=$?
refused "a library whose sha256 is not the pinned digest is refused" "${rc}" wrongdigest "is not the expected"
sed 's/vj = 0.1 m = 0.1052/vj = 0.3357 m = 0.1052/' "${LIB}" > "${T}/fixed.lib"; mkspec "${T}/fixed.lib" "${T}/fixed.json"
gen fixed "${T}/fixed" --f0 4.1e9 --varactor overlay --svaricap-lib "${T}/fixed.lib" --svaricap-spec "${T}/fixed.json"; rc=$?
refused "a library that already carries the fix is refused (never double-patched)" "${rc}" fixed "already carries the upstream fix"
gen fixedstock "${T}/fixedstock" --f0 4.1e9 --varactor stock --svaricap-lib "${T}/fixed.lib" --svaricap-spec "${T}/fixed.json"; rc=$?
refused "  ...for the stock variant too" "${rc}" fixedstock "already carries the upstream fix"
grep -v -F 'vj = 0.1 m = 0.1052' "${LIB}" > "${T}/nocard.lib"; mkspec "${T}/nocard.lib" "${T}/nocard.json"
gen nocard "${T}/nocard" --f0 4.1e9 --varactor overlay --svaricap-lib "${T}/nocard.lib" --svaricap-spec "${T}/nocard.json"; rc=$?
refused "a subcircuit without the v0.3.0 card is refused" "${rc}" nocard "no deck written"
grep -v '^nmvcap1 ' "${LIB}" > "${T}/shape.lib"; mkspec "${T}/shape.lib" "${T}/shape.json"
gen shape "${T}/shape" --f0 4.1e9 --varactor overlay --svaricap-lib "${T}/shape.lib" --svaricap-spec "${T}/shape.json"; rc=$?
refused "a subcircuit of another shape is refused, not renamed by guesswork" "${rc}" shape "expected 2 and 3"
grep -v '^\.ends sg13_hv_svaricap' "${LIB}" > "${T}/noends.lib"; mkspec "${T}/noends.lib" "${T}/noends.json"
gen noends "${T}/noends" --f0 4.1e9 --varactor stock --svaricap-lib "${T}/noends.lib" --svaricap-spec "${T}/noends.json"; rc=$?
refused "an unterminated subcircuit is refused" "${rc}" noends "expected one .subckt"
GEN_ENV=(-u PDK_ROOT -u SG13G2_NGSPICE_MODELS)
gen nopdk "${T}/nopdk" --f0 4.1e9 --varactor overlay; rc=$?
GEN_ENV=()
refused "no library to derive from is refused with the remedy" "${rc}" nopdk "set PDK_ROOT"
gen pdklib "${T}/pdklib" --f0 4.1e9 --varactor pdk --svaricap-lib "${LIB}"; rc=$?
refused "--svaricap-lib without a deck-local variant is refused" "${rc}" pdklib "go with --varactor stock or"
gen fancy "${T}/fancy" --f0 4.1e9 --varactor fancy; rc=$?
refused "an unknown variant is refused" "${rc}" fancy "is not one of pdk, stock, overlay"

# ---- --grid: --only keeps those corners, in decks and plan alike; a bad library refuses first -----
UNITS="${T}/units.csv"; units_csv "${UNITS}"
gen grid "${T}/grid" --grid "${UNITS}" "${T}/gout" --nper 9 --only tt_typ_typ 125 --only ss_bcs_wcs 27 \
  --nodeset --varactor overlay "${PAIR[@]}"; rc=$?
eq "--grid --only generated" "${rc}" 0
eq "the plan holds exactly the two requested corners, in grid order" \
   "$(tail -n +2 "${T}/gout/grid-plan.csv" | cut -d, -f1,2 | tr '\n' ' ')" "tt_typ_typ,125 ss_bcs_wcs,27 "
eq "  ...each with its own carrier, read from the units CSV" \
   "$(tail -n +2 "${T}/gout/grid-plan.csv" | cut -d, -f3 | tr '\n' ' ')" "4.100000e+09 4.200000e+09 "
eq "  ...and the nine-period spacing the reducer must read back" "$(tail -n +2 "${T}/gout/grid-plan.csv" | cut -d, -f9 | sort -u)" "9"
eq "only the requested corner directories exist" "$(for d in "${T}"/gout/*/; do basename "${d}"; done | sort | tr '\n' ' ')" "ss_bcs_wcs_27C tt_typ_typ_125C "
count "every generated deck carries the overlay" "${T}/gout/ss_bcs_wcs_27C/svar_deck.spice" "vj = 0.3357 m = 0.1052" 1
has "every generated request carries the operating-point guess" "$(cat "${T}/gout/ss_bcs_wcs_27C/request-isf-post79.json")" '"nodeset"'
gen stray "${T}/stray" --grid "${UNITS}" "${T}/sout" --nper 9 --only tt_typ_typ 20; rc=$?
refused "--only outside the grid is refused" "${rc}" stray "is not a corner of the grid"
absent "  ...and no plan is written" "${T}/sout/grid-plan.csv"
gen gridbad "${T}/gridbad" --grid "${UNITS}" "${T}/gbout" --nper 9 --varactor overlay \
  --svaricap-lib "${LIB}" --svaricap-spec "${T}/zero.json"; rc=$?
refused "--grid with an unpinned library refuses before the first corner" "${rc}" gridbad "is not the expected"
absent "  ...no plan is written" "${T}/gbout/grid-plan.csv"
# the pair is validated and rendered ONCE per invocation and handed to every corner (issue #646):
# the library is opened a single time for a two-corner grid, not once per corner
OPENS="$(cd "${T}" && python3 - "${GEN}" "${LIB}" --grid "${UNITS}" "${T}/once" --nper 9 \
          --only tt_typ_typ 125 --only ss_bcs_wcs 27 --varactor overlay "${PAIR[@]}" <<'PY'
import contextlib, io, os, runpy, sys
opens, lib = [], os.path.realpath(sys.argv[2])
sys.argv = [sys.argv[1]] + sys.argv[3:]
_open = io.open
def counting_open(file, *a, **k):
    if isinstance(file, (str, bytes, os.PathLike)) and os.path.realpath(os.fsdecode(file)) == lib:
        opens.append(1)
    return _open(file, *a, **k)
io.open = counting_open
with contextlib.redirect_stdout(io.StringIO()):
    runpy.run_path(sys.argv[0], run_name="__main__")
print(len(opens))
PY
)"
eq "the grid renders the varactor pair once, not once per corner" "${OPENS}" "1"
eq "  ...and still writes both corners' decks and provenance" \
   "$(ls "${T}"/once/*C/svar_deck.spice "${T}"/once/*C/varactor-provenance.json | wc -l | tr -d ' ')" "4"
gen full "${T}/full" --grid "${UNITS}" "${T}/fout" --nper 9; rc=$?
eq "--grid without --only is the whole 135-corner grid" "$(tail -n +2 "${T}/fout/grid-plan.csv" | wc -l | tr -d ' ')" "135"
eq "  ...the 125 C corner on its own carrier, not the fallback" \
   "$(grep '^tt_typ_typ,125,' "${T}/fout/grid-plan.csv" | cut -d, -f3,4)" "4.100000e+09,oscillator-core-fleet-grid"

# ---- --nodeset and --save-vdiff -------------------------------------------------------------------
python3 - "${T}/gout/tt_typ_typ_125C/request-isf-post79.json" "${NODESET}" <<'PY' && pass "--nodeset carries gen_nodeset.py's operating point and pins its engine" \
  || fail "--nodeset carries gen_nodeset.py's operating point and pins its engine"
import json, subprocess, sys
r = json.load(open(sys.argv[1]))
want = json.loads(subprocess.check_output([sys.executable, sys.argv[2]]))
sys.exit(0 if r["engine_version"] == "47" and r["options"]["nodeset"] == [{"match": {}, "values": want}] else 1)
PY
hasnt "without --nodeset no hint and no engine pin" "$(cat "${T}/ovl/request-isf-post79.json")" "nodeset"
hasnt "  ...no engine_version" "$(cat "${T}/ovl/request-isf-post79.json")" "engine_version"
gen sv "${T}/sv" --f0 4.1e9 --nper 9 --save-vdiff; rc=$?
eq "--save-vdiff generated" "${rc}" 0
eq "--save-vdiff saves only v(vdiff)" "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['options'].get('save_vectors'))" "${T}/sv/request-isf-post79.json")" "['v(vdiff)']"
eq "without --save-vdiff the key is absent" "$(python3 -c "import json,sys; print('save_vectors' in json.load(open(sys.argv[1]))['options'])" "${T}/ovl/request-isf-post79.json")" "False"
same "--save-vdiff leaves the deck alone" "${T}/sv/vco_isf_body.spice" "${T}/dflt/vco_isf_body.spice"

# ---- --noise at one corner ------------------------------------------------------------------------
gen n125 "${T}/n125" --noise tank --process tt_typ_typ --temp 125 --varactor overlay --nodeset "${PAIR[@]}"; rc=$?
eq "one-corner noise request generated" "${rc}" 0
N="${T}/n125/request-noise-tank-tt_typ_typ_125C.json"
eq "  ...named for its corner" "$(basename "${T}"/n125/request-*.json)" "request-noise-tank-tt_typ_typ_125C.json"
python3 - "${N}" <<'PY' && pass "  ...at that corner, band centre, noise analysis, 7 points" \
  || fail "  ...at that corner, band centre, noise analysis, 7 points"
import json, sys
r = json.load(open(sys.argv[1]))
ok = ([p["name"] for p in r["corners"]["process"]] == ["tt_typ_typ"] and r["corners"]["temperature_c"] == [125]
      and r["corners"]["supply_v"] == {"vct": [1.65]} and "supply_v" in r["corners"]
      and r["analysis"] == {"kind": "noise", "args": "v(OUTP,OUTN) IPROBE lin 7 3e9 9e9"}
      and [m["name"] for m in r["measurements"]] == [f"inoise_{k}" for k in range(7)]
      and r["engine_version"] == "47" and len(r["options"]["nodeset"][0]["values"]) > 0)
sys.exit(0 if ok else 1)
PY
count "  ...its body on the deck-local varactor" "${T}/n125/vco_noise_tank_body.spice" " svar_deck w=3.74e-6" 32
hasnt "  ...no .ic (noise runs from the operating point)" "$(cat "${T}/n125/vco_noise_tank_body.spice")" ".ic "
eq "  ...the tank probe last" "$(tail -1 "${T}/n125/vco_noise_tank_body.spice")" "IPROBE OUTN OUTP dc 0 ac 1"
gen n27 "${T}/n27" --noise tail --process ss_bcs_wcs --temp 27 --varactor stock "${PAIR[@]}"; rc=$?
eq "--temp alone names a corner too (stock tail at 27 C)" "$(basename "${T}"/n27/request-*.json)" "request-noise-tail-ss_bcs_wcs_27C.json"
gen n0 "${T}/n0" --noise tank; rc=$?
eq "the pilot's noise request keeps its name" "$(basename "${T}"/n0/request-*.json)" "request-noise-tank-post79.json"
eq "  ...and its corner" "$(python3 -c "import json,sys; r=json.load(open(sys.argv[1])); print([p['name'] for p in r['corners']['process']], r['corners']['temperature_c'], 'nodeset' in r['options'], 'engine_version' in r)" "${T}/n0/request-noise-tank-post79.json")" "['tt_typ_typ'] [27] False False"
gen ng "${T}/ng" --noise tank --all-corners; rc=$?
eq "--all-corners keeps its name" "$(basename "${T}"/ng/request-*.json)" "request-noise-tank-grid.json"
eq "  ...and the whole grid" "$(python3 -c "import json,sys; r=json.load(open(sys.argv[1])); print(len(r['corners']['process']), r['corners']['temperature_c'])" "${T}/ng/request-noise-tank-grid.json")" "45 [-40, 27, 125]"

# ---- run_pn_sweep.sh: PN_SWEEP_VARACTOR reaches the generator, default needs no PDK ---------------
gen bogus "${T}/bogus" --varactor stock --svaricap-lib "${LIB}" --svaricap-spec "${SPEC}"; rc=$?
eq "(setup) stock deck for the digest comparison" "${rc}" 0
( cd "${T}" && env -u PDK_ROOT -u SG13G2_NGSPICE_MODELS PN_SWEEP_VARACTOR=bogus "${SWEEP}" --generate "${T}/sw-bogus" ) > "${T}/sw-bogus.out" 2>&1; rc=$?
if [[ ${rc} -ne 0 ]] && grep -q "PN_SWEEP_VARACTOR='bogus'" "${T}/sw-bogus.out"; then pass "the entry point refuses a value that is not overlay or stock"
else fail "the entry point refuses a value that is not overlay or stock: rc=${rc} $(head -c 200 "${T}/sw-bogus.out")"; fi
absent "  ...and generates nothing" "${T}/sw-bogus/grid-plan.csv"
( cd "${T}" && env -u PDK_ROOT -u SG13G2_NGSPICE_MODELS PN_SWEEP_F0_UNITS="${UNITS}" "${SWEEP}" --generate "${T}/sw-plain" ) > "${T}/sw-plain.out" 2>&1; rc=$?
eq "without the knob --generate needs no PDK (the PDK's own subcircuit)" "${rc}" 0
eq "  ...all 135 corners" "$(tail -n +2 "${T}/sw-plain/grid-plan.csv" | wc -l | tr -d ' ')" "135"
absent "  ...no deck-local varactor anywhere" "${T}/sw-plain/tt_typ_typ_125C/svar_deck.spice"
( cd "${T}" && env -u PDK_ROOT -u SG13G2_NGSPICE_MODELS PN_SWEEP_F0_UNITS="${UNITS}" PN_SWEEP_VARACTOR=overlay "${SWEEP}" --generate "${T}/sw-ovl" ) > "${T}/sw-ovl.out" 2>&1; rc=$?
if [[ ${rc} -ne 0 ]] && grep -q "set PDK_ROOT" "${T}/sw-ovl.out"; then pass "PN_SWEEP_VARACTOR=overlay reaches the generator (refused here: no pinned library)"
else fail "PN_SWEEP_VARACTOR=overlay reaches the generator: rc=${rc} $(head -c 300 "${T}/sw-ovl.out")"; fi
absent "  ...no plan is written" "${T}/sw-ovl/grid-plan.csv"
# the whole grid on the overlay, through --svaricap-lib as the entry point would with a pinned PDK_ROOT
gen swreal --grid "${UNITS}" "${T}/sw-real" --nper 9 --varactor overlay "${PAIR[@]}"; rc=$?
eq "--grid --varactor overlay over the whole grid" "${rc}" 0
eq "  ...135 decks carry the sanctioned card" "$(grep -l -F 'vj = 0.3357 m = 0.1052' "${T}"/sw-real/*C/svar_deck.spice | wc -l | tr -d ' ')" "135"
eq "  ...135 provenance files" "$(ls "${T}"/sw-real/*C/varactor-provenance.json | wc -l | tr -d ' ')" "135"

echo "${fails} failure(s)"
[[ ${fails} -eq 0 ]] || exit 1
echo "all cases passed"
