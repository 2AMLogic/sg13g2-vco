#!/usr/bin/env bash
# Regenerates every input and request in this directory from committed sources. Pure text
# transforms and byte copies; no simulation runs here. Requests: gen_requests.py (same directory).
#
#   vco_core_body.spice        design/vco.spice's device section + observation nodes + the 10 mV .ic,
#                              derived here exactly as klt-sim/README.md's recipe derives it and then
#                              required to be BYTE-IDENTICAL to ../remeasure-nonhot-post79/vco_core_body.spice
#                              (sha256 9ce081a6...), the body the graded -40/27 C rows were measured on
#   vco_core_body_rd125.spice  the same body with the 32 varactor instances on `svar_loc`, the local
#                              copy of the PDK subckt whose ONLY change is `dsubw tnom = 125` (the 'rd'
#                              variant of ../hot-startup-trace; operator ruling on #50, 2026-12-06)
#   svar_rd125.spice           byte copy of ../hot-startup-trace/svar-rd.spice
#   sg13g2_inductor_em.spice   byte copy of sim/inductor-model/sg13g2_inductor_em.spice
set -euo pipefail
cd "$(dirname "$0")"
REPO="$(git rev-parse --show-toplevel)"

# 1. The PDK body, derived from today's design/vco.spice and checked against the re-measure's.
{
  echo ".include sg13g2_inductor_em.spice"
  awk '/^\*\*\*\* begin user architecture code/ { exit }
       /^\*\*/ { next } /^[[:space:]]*\.save[[:space:]]/ { next } { print }' "${REPO}/design/vco.spice"
  echo "Bvdiff VDIFF 0 V = V(OUTP) - V(OUTN)"
  echo "Bvcm VCM 0 V = (V(OUTP) + V(OUTN)) / 2"
  echo ".ic v(OUTP)=3.305 v(OUTN)=3.295"
} > vco_core_body.spice
cmp vco_core_body.spice ../remeasure-nonhot-post79/vco_core_body.spice \
  || { echo "error: design/vco.spice's device section no longer matches the body the -40/27 C rows were measured on." >&2; exit 1; }
echo "design/vco.spice $(sha256sum "${REPO}/design/vco.spice" | cut -c1-64)"
echo "vco_core_body.spice $(sha256sum vco_core_body.spice | cut -c1-64)  (== remeasure-nonhot-post79)"

# 2. The non-PDK inductor model, byte-identical to the re-measure's copy.
cp "${REPO}/sim/inductor-model/sg13g2_inductor_em.spice" sg13g2_inductor_em.spice
cmp sg13g2_inductor_em.spice ../remeasure-nonhot-post79/sg13g2_inductor_em.spice \
  || { echo "error: sim/inductor-model/sg13g2_inductor_em.spice differs from the re-measure's copy." >&2; exit 1; }

# 3. The 'rd' varactor copy: the #303 file, unchanged.
cp ../hot-startup-trace/svar-rd.spice svar_rd125.spice
grep -q '^\.model dsubw d tnom = 125 is = 2.45E-17 jsw = 5.959E-10 n = 4 ns = 1.029 cjo = 1.444E-15 vj = 0.1 ' svar_rd125.spice \
  || { echo "error: svar_rd125.spice does not carry the ruled dsubw card (tnom = 125, vj = 0.1)." >&2; exit 1; }
grep -q '^+ tr = 27$' svar_rd125.spice \
  || { echo "error: svar_rd125.spice: the OSDI varactor's own reference temperature must stay tr = 27." >&2; exit 1; }

# 4. The rd body: the PDK body with the varactor instances on the local copy. Nothing else changes
#    (the inductor include, the HBTs, VSUP, VCT, the observation nodes and the .ic are the same bytes).
{
  sed -e 's/^\(\.include sg13g2_inductor_em\.spice\)$/\1\n.include svar_rd125.spice/' \
      -e 's/ sg13_hv_svaricap / svar_loc /g' vco_core_body.spice
} > vco_core_body_rd125.spice
n_pdk="$(grep -c ' sg13_hv_svaricap ' vco_core_body.spice)"
n_rd="$(grep -c ' svar_loc ' vco_core_body_rd125.spice)"
[[ "${n_pdk}" -eq 32 && "${n_rd}" -eq 32 ]] || { echo "error: expected 32 varactor instances on each body, got ${n_pdk} / ${n_rd}." >&2; exit 1; }
diff <(sed -e '/^\.include svar_rd125\.spice$/d' -e 's/ svar_loc / sg13_hv_svaricap /g' vco_core_body_rd125.spice) vco_core_body.spice >/dev/null \
  || { echo "error: the rd body differs from the PDK body beyond the varactor include and the 32 instance names." >&2; exit 1; }
echo "vco_core_body_rd125.spice $(sha256sum vco_core_body_rd125.spice | cut -c1-64)  (32 instances on svar_loc)"
echo "svar_rd125.spice $(sha256sum svar_rd125.spice | cut -c1-64)  (== hot-startup-trace/svar-rd.spice)"
echo "sg13g2_inductor_em.spice $(sha256sum sg13g2_inductor_em.spice | cut -c1-64)  (== sim/inductor-model)"

# 5. The requests.
python3 gen_requests.py
