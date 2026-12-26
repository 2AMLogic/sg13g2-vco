#!/usr/bin/env bash
# Simulator-free DRIVER-BOUNDARY fixture for the raw-waveform gate (issue
# #157). It runs the real sim/phase-noise/run_isf_pilot.sh from a throwaway
# tree of the pilot's inputs in which only the outside world is stubbed: design/
# netlist.sh and sim/tools/build-osdi.sh (no xschem/OpenVAF), a fake PDK
# model tree, and a fake `ngspice` on PATH that writes a chosen wrdata trace.
# No ngspice, PDK or xschem is used; nothing is written to the real repo.
#
# Asserted per faulty trace (reference run, and a perturbed run):
#   * the driver exits non-zero and names the offending run and the reason;
#   * the frozen decks and logs are retained;
#   * no <id>.md summary is published.
# A complete valid trace passes the gate and the driver proceeds into the
# perturbed runs (the existing extraction path); on that run the port-noise
# step's progress line and published CSV are pinned (issue #652).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL_REPO="$(cd "${HERE}/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fails=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; fails=$((fails + 1)); }

# ---- throwaway tree of the pilot's inputs, with stubs -----------------------
# Stage only what run_isf_pilot.sh reads, by path: the driver sources its
# bench files and captures the netlist, inductor model, init and overlay
# script. Real contents and executable modes are kept, and a named input that
# cannot be copied stops the fixture here. A new pilot input must join this
# list -- until it does the real driver fails inside the private tree.
R="${T}/repo"
for f in design/vco.spice sim/env.sh sim/lib.sh \
         sim/oscillator-core/osc_bench.sh \
         sim/inductor-model/sg13g2_inductor_em.spice \
         sim/tools/svaricap_overlay.py sim/phase-noise/.spiceinit \
         sim/phase-noise/pn_bench.sh sim/phase-noise/run_isf_pilot.sh \
         sim/phase-noise/testbench/tb_vco_isf_impulse.spice.tmpl \
         sim/phase-noise/testbench/tb_vco_port_noise.spice.tmpl; do
  mkdir -p "${R}/$(dirname "${f}")" \
    && cp --preserve=mode "${REAL_REPO}/${f}" "${R}/${f}" \
    || { echo "error: cannot stage ${f} into the fixture tree" >&2; exit 1; }
done
printf '#!/usr/bin/env bash\nexit 0\n' > "${R}/design/netlist.sh"
printf '#!/usr/bin/env bash\nexit 0\n' > "${R}/sim/tools/build-osdi.sh"
chmod +x "${R}/design/netlist.sh" "${R}/sim/tools/build-osdi.sh"
PDKR="${T}/pdk"; M="${PDKR}/ihp-sg13g2/libs.tech/ngspice/models"
mkdir -p "${M}" "${T}/osdi-out"
# build-osdi.sh never writes the PDK (issue #96): consumers resolve the OSDI
# library from SG13G2_OSDI_DIR, so the stub model lives in a scratch dir.
export SG13G2_OSDI_DIR="${T}/osdi-out"
for f in cornerHBT cornerCAP sg13g2_hbt_mod; do echo "* stub" > "${M}/${f}.lib"; done
# cornerMOShv references both svaricap libraries, as the real one does, so the
# capture closure brings both into the bundle for the overlay to patch.
printf '* stub\n.LIB mos_tt\n  .include sg13g2_svaricaphv_mod.lib\n.ENDL\n.LIB mos_mm\n  .include sg13g2_svaricaphv_mod_mismatch.lib\n.ENDL\n' > "${M}/cornerMOShv.lib"
# svaricap stand-ins (issue #95): the driver's capture applies the fail-closed
# svaricap vj overlay, which refuses anything but the v0.3.0 bytes. Each
# stand-in carries the one dsubw card line the overlay edits, and the overlay's
# expected-digest table is swapped for the stand-ins' digests through the
# self-test hook SVARICAP_OVERLAY_SPEC (as sim/tests/test-model-bundle.sh does).
for f in sg13g2_svaricaphv_mod sg13g2_svaricaphv_mod_mismatch; do
  printf '* %s stub\n.model dsubw d is = 2.45E-17 n = 4 vj = 0.1 m = 0.1052 cjp = 1.117E-09\n' "${f}" > "${M}/${f}.lib"
done
printf '{"sg13g2_svaricaphv_mod.lib": "%s", "sg13g2_svaricaphv_mod_mismatch.lib": "%s"}\n' \
  "$(sha256sum "${M}/sg13g2_svaricaphv_mod.lib" | cut -d' ' -f1)" \
  "$(sha256sum "${M}/sg13g2_svaricaphv_mod_mismatch.lib" | cut -d' ' -f1)" > "${T}/svaricap-spec.json"
export SVARICAP_OVERLAY_SPEC="${T}/svaricap-spec.json"
echo stub > "${SG13G2_OSDI_DIR}/mosvar.osdi"

BIN="${T}/bin"; mkdir -p "${BIN}"
cat > "${BIN}/ngspice" <<'STUB'
#!/usr/bin/env bash
# fake ngspice: -b <netlist>. Port-noise decks print a valid table; transient
# decks write the wrdata file named in the deck, per FAKE_MODE / FAKE_RUN.
[[ "$1" == "--version" ]] && { echo "** ngspice-99 (stub)"; exit 0; }
net="$2"
if grep -q '^noise' "${net}"; then
  # FAKE_NOISE breaks the table on purpose (or omits it): the pilot must
  # refuse the spectrum before it spends a transient on it.
  if [[ "${FAKE_NOISE:-}" != "no-table" ]]; then
    echo "Index   frequency       inoise_spectrum"; echo "-----------------------------"
    echo "0	3e9 2e-11"
    case "${FAKE_NOISE:-}" in
      nan-value)     echo "1	6e9 nan" ;;
      nan-frequency) echo "1	NaN 4e-11" ;;
      nul-value)     printf '1\t6e9 4\000e-11\n' ;;
      *)             echo "1	6e9 4e-11" ;;
    esac
    echo "2	9e9 3e-11"; echo
  fi
  exit 0
fi
out="$(sed -n 's/^wrdata \([^ ]*\) .*/\1/p' "${net}" | head -1)"
run="${out#pn_}"; run="${run%_vdiff}"
mode=ok; [[ "${run}" == "${FAKE_RUN:-}" ]] && mode="${FAKE_MODE}"
good() { awk 'BEGIN { for (i = 0; i <= 2000; i++) { t = i * 5e-12; printf "%.6e %.6e\n", t, 0.4*sin(6.283185307179586*5.384e9*t) } }'; }
case "${mode}" in
  ok) good > "${out}" ;;
  isf-write-error)
    good > "${out}"
    # The pilot already wrote the header. Fail the append of the first ISF row.
    ln -sf /dev/full "${ISF_CSV}" || exit 1 ;;
  missing) ;;
  empty) : > "${out}" ;;
  malformed) { good | head -300; echo "1.6e-9 oops"; good | tail -n +302; } > "${out}" ;;
  nan) good | awk 'NR==700 { print $1, "nan"; next } { print }' > "${out}" ;;
  inf) good | awk 'NR==700 { print $1, "-inf"; next } { print }' > "${out}" ;;
  overflow) good | awk 'NR==700 { print $1, "1e999"; next } { print }' > "${out}" ;;
  overflow-time) good | awk 'NR==700 { print "-1e999", $2; next } { print }' > "${out}" ;;
  unordered) good | awk 'NR==700 { print "1e-12", $2; next } { print }' > "${out}" ;;
  truncated) good | head -300 > "${out}" ;;
esac
exit 0
STUB
chmod +x "${BIN}/ngspice"

records() { ls "${R}/sim/phase-noise/records" 2>/dev/null; }
run_driver() { # <fake-run> <fake-mode> [<fake-noise>]; sets OUT, RC
  rm -rf "${R}/sim/phase-noise/records" "${R}/sim/phase-noise/corners" "${R}/sim/phase-noise/netlist-snapshots"
  mkdir -p "${R}/sim/phase-noise/records"
  OUT="$(cd "${R}" && PATH="${BIN}:${PATH}" PDK_ROOT="${PDKR}" PDK=ihp-sg13g2 \
         FAKE_RUN="$1" FAKE_MODE="$2" FAKE_NOISE="${3:-}" "${R}/sim/phase-noise/run_isf_pilot.sh" 2>&1)"; RC=$?
}
has_summary() { compgen -G "${R}/sim/phase-noise/records/*.md" >/dev/null; }

for mode in missing empty malformed nan inf overflow overflow-time unordered truncated; do
  for run in ref tank_r1; do
    run_driver "${run}" "${mode}"
    want="$mode"; case "${mode}" in missing) want="wrote no trace" ;; overflow|overflow-time|nan|inf) want="reason: nonfinite" ;;
      empty|malformed|unordered|truncated) want="reason: ${mode}" ;; esac
    ok=1
    [[ "${RC}" -ne 0 ]] || ok=0
    grep -q "error: .*${run}.*${want}\|error: run ${run}.*${want}" <<<"${OUT}" || ok=0
    has_summary && ok=0
    compgen -G "${R}/sim/phase-noise/netlist-snapshots/*/${run}.spice" >/dev/null || ok=0
    compgen -G "${R}/sim/phase-noise/corners/*/${run}.log" >/dev/null || ok=0
    if [[ "${ok}" == 1 ]]; then pass "${run} ${mode}: nonzero, named, decks+logs kept, no summary"
    else fail "${run} ${mode}: rc=${RC} summary=$(has_summary && echo yes || echo no)"; echo "${OUT}" | tail -5; fi
  done
done

# complete valid traces: the gate passes everywhere and the driver proceeds
# into the perturbed runs (a pure sine carries no ISF, so the later ensemble
# check -- a different, existing guard -- may still stop it).
run_driver none ok
if ! grep -q "raw differential trace" <<<"${OUT}" && grep -q '^\[ref\]' <<<"${OUT}" \
   && grep -q '^\[tank_r1\]' <<<"${OUT}"; then
  pass "valid traces pass the gate and reach the extraction path"
else fail "valid traces: rc=${RC}"; echo "${OUT}" | tail -8; fi
# The port-noise step reads S_i through the ONE median (issue #652). The stub's
# 3-point table (2e-11, 4e-11, 3e-11) has median 3e-11 at each port, and the
# driver prints it on the same progress line as before, before any transient.
# The published port-noise CSV is the same table, row for row.
line() { # <name> <output> <exact line>
  if grep -Fxq -- "$3" <<<"$2"; then pass "$1"; else fail "$1: no line '$3' in: $(head -c 300 <<<"$2")"; fi
}
for port in tank tail; do
  line "[pnoise_${port}] progress line carries the shared median" "${OUT}" \
    "[pnoise_${port}] median inoise = 3.00000000e-11 A/sqrt(Hz)"
done
eq() { if [[ "$2" == "$3" ]]; then pass "$1"; else fail "$1: got '$2', want '$3'"; fi; }
PN_CSV="$(ls "${R}"/sim/phase-noise/records/*-pilot-portnoise.csv 2>/dev/null | head -1)"
eq "published port-noise CSV, row for row" "$(cat "${PN_CSV}")" "port,freq_hz,inoise_a_per_sqrt_hz
tank,3e9,2e-11
tank,6e9,4e-11
tank,9e9,3e-11
tail,3e9,2e-11
tail,6e9,4e-11
tail,9e9,3e-11"

# A broken port-noise spectrum is a broken measurement (issue #137): refused
# before a single transient is spent, nothing published. Its rows reach S_i
# through the shared median (issue #652); a non-finite frequency is refused by
# the log adapter's own gate, and a log without a table yields no row at all.
# (a NUL byte is shown as '@': command substitution would drop it)
noise_csv() { tr '\0' '@' < "$(ls "${R}"/sim/phase-noise/records/*-pilot-portnoise.csv 2>/dev/null | head -1)"; }
refused() { # <fake-noise> [<rows the refused record published>]
  run_driver none ok "$1"
  local ok=1 want="port,freq_hz,inoise_a_per_sqrt_hz"
  [[ "${RC}" -ne 0 ]] || ok=0
  grep -q '^\[pnoise_tank\] median inoise = nan A/sqrt(Hz)' <<<"${OUT}" || ok=0
  grep -qE "^error: the tank-port noise spectrum is missing or non-finite \(median = 'nan'\); see .*/pnoise_tank\.log$" <<<"${OUT}" || ok=0
  grep -q '^\[ref\]' <<<"${OUT}" && ok=0
  has_summary && ok=0
  if [[ "${ok}" == 1 ]]; then pass "noise ${1}: refused before any transient, no summary"
  else fail "noise ${1}: rc=${RC} summary=$(has_summary && echo yes || echo no)"; echo "${OUT}" | tail -5; fi
  [[ -n "${2:-}" ]] && want="${want}"$'\n'"${2}"
  eq "noise ${1}: the port-noise CSV the refused record published" "$(noise_csv)" "${want}"
}
refused nan-value "tank,3e9,2e-11
tank,6e9,nan
tank,9e9,3e-11
tail,3e9,2e-11
tail,6e9,nan
tail,9e9,3e-11"
refused nan-frequency "tank,3e9,2e-11
tank,NaN,4e-11
tank,9e9,3e-11
tail,3e9,2e-11
tail,NaN,4e-11
tail,9e9,3e-11"
# a NUL byte inside a current must reach the gate, not be stripped on the way
refused nul-value "tank,3e9,2e-11
tank,6e9,4@e-11
tank,9e9,3e-11
tail,3e9,2e-11
tail,6e9,4@e-11
tail,9e9,3e-11"
refused no-table ""

# Observe the pilot's state just before its normal EXIT trap removes the
# scratch directory. Export the CSV path to the simulator stub in this case.
cat >> "${R}/sim/phase-noise/pn_bench.sh" <<'PROBE'
export ISF_CSV
trap '
  echo "completed=${n_realizations:-unset}"
  if [[ -s "${WORKDIR}/pn_tank_r1_vdiff" ]]; then echo "tank_r1 trace retained"; fi
  cleanup
' EXIT
PROBE
LC_ALL=C run_driver tank_r1 isf-write-error
if [[ "${RC}" -ne 0 ]] && grep -Fq 'No space left on device' <<<"${OUT}" \
   && grep -Fxq 'completed=0' <<<"${OUT}" && grep -Fxq 'tank_r1 trace retained' <<<"${OUT}"; then
  pass "ISF append failure stops the pilot before trace removal or counting"
else fail "ISF append failure: rc=${RC}"; echo "${OUT}" | tail -8; fi

if [[ "${fails}" -ne 0 ]]; then echo "${fails} check(s) failed"; exit 1; fi
echo "all cases passed"
