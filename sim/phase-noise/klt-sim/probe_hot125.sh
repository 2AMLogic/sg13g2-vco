#!/usr/bin/env bash
# One-corner probe of the phase-noise deck at 125 C under the sanctioned varactor overlay
# (issue #629). It does NOT grade row 4 and does NOT submit the 135-corner grid: every request
# here is ONE corner (tt_typ_typ, Vctrl 1.65 V, VDD 3.3 V) at the graded spacing (--nper 9).
#
#   probe_hot125.sh generate OUTDIR   every arm's request + deck (+ its plan row); no SPICE, no fleet
#   probe_hot125.sh check    OUTDIR   `klt sim --dry-run` each arm: composes its units, runs nothing
#   probe_hot125.sh submit   OUTDIR   all of them to the batch fleet in ONE --batch-set (the pinned klt)
#   probe_hot125.sh collect  OUTDIR   returned units -> the layout reduce_pn_grid.sh reads; sizes; failure lines
#   probe_hot125.sh reduce   OUTDIR   run_pn_sweep.sh --reduce per ISF arm, then the comparison
#   probe_hot125.sh local-noise OUTDIR  the twelve port-noise arms, one unit each, on this host's engine
#   probe_hot125.sh local-isf OUTDIR [ARM]  the ISF arms, each unit cut out as its own one-unit request
#
# SPICE NEVER RUNS HERE, with two bounded exceptions, both for one-unit requests only. --submit
# goes to the Spot batch fleet (klt sim --batch-set, --wait-for-capacity 600), through the repo's
# pinned klt (.github/klt-version, via .github/scripts/klt-pin.sh). No multi-unit request ever
# runs locally: --local-noise and --local-isf take single-unit requests with `--backend local`,
# strictly one after another. They exist for the day the fleet cannot launch (2026-12-24: its
# shared vCPU budget was over-reserved, 992 of 224 vCPU held by launch reservations, 0 in use,
# the oldest 30 h old) and for a pre-flight before a fleet submit. Which engine produced a
# report is in the report's `environment`; a record built on these says so.
#
# THE ARMS. An arm is one request; the arm's name is its request file's stem, so the batch-set
# gives each its own directory under OUTDIR/run/<arm>/.
#   isf-<T>c-<variant>          the six ISF transients (1 reference + 4 tank-port + 1 tail-port)
#     variant = overlay | stock | pdk
#       overlay  svar_deck.spice = the v0.3.0 sg13_hv_svaricap subcircuit with ONLY
#                vj = 0.1 -> 0.3357 -- the sanctioned card (sim/README.md "Model overlay policy")
#       stock    the same file with the v0.3.0 card unchanged: the matched control. The two
#                decks differ in that one line and in nothing else.
#       pdk      the deck the graded grid generates today: the PDK's own subcircuit straight
#                out of the corner library, no deck-local file
#   isf-125c-overlay-savevdiff  the overlay arm again with options.save_vectors = ["v(vdiff)"]
#   noise-<port>-<T>c-<variant> one port-noise unit each (tank, tail)
# Every request carries the same operating-point guess (gen_isf_request.py --nodeset) and pins
# engine_version 47, the engine that guess was validated on, so no arm's result is the fleet
# ngspice-47 operating-point failure (klayout-tools#9182) rather than the card under test.
#
# THE CARRIER is taken from a 125 C oscillator run, never the 27 C fallback: PN_HOT125_UNITS
# (default: the #50 closeout's units CSV, whose hot row ran on the ruled `rd` card), read
# through the same `gen_isf_request.py --grid` path the graded grid uses, so each ISF arm has a
# grid-plan.csv row and `run_pn_sweep.sh --reduce` reports the measured carrier against the
# plan's (f0_grid_error_pct).
#
# Other knobs: PN_HOT125_PROCESS (tt_typ_typ), PN_HOT125_NPER (9), PN_HOT125_MAX_IN_FLIGHT (4),
# PN_HOT125_SVARICAP_LIB (--svaricap-lib; default $PDK_ROOT's library, via sim/env.sh).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/.." && pwd)"; SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
ROOT="$(cd "${SIM_DIR}/.." && pwd)"
GEN="${HERE}/gen_isf_request.py"
UNITS="${PN_HOT125_UNITS:-${SIM_DIR}/oscillator-core/records/20261206-204103-682295e6-pvt-grid-closeout-pvt-grid-units.csv}"
PROC="${PN_HOT125_PROCESS:-tt_typ_typ}"
NPER="${PN_HOT125_NPER:-9}"
MAX_IN_FLIGHT="${PN_HOT125_MAX_IN_FLIGHT:-4}"
SVAR_LIB="${PN_HOT125_SVARICAP_LIB:-}"
# arm name, temperature, varactor variant, extra generator flags
ISF_ARMS=(
  "isf-125c-overlay 125 overlay"
  "isf-125c-stock 125 stock"
  "isf-27c-overlay 27 overlay"
  "isf-27c-stock 27 stock"
  "isf-125c-overlay-savevdiff 125 overlay --save-vdiff"
  "isf-125c-pdk 125 pdk"
  "isf-27c-pdk 27 pdk"
)
NOISE_VARIANTS=(overlay stock pdk)
TEMPS=(125 27)
PORTS=(tank tail)

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'; }

varactor_args() {  # varactor_args <variant>: sets VARGS, the generator's varactor flags
  case "$1" in
    pdk) VARGS=() ;;
    stock | overlay)
      VARGS=(--varactor "$1")
      if [[ -n "${SVAR_LIB}" ]]; then VARGS+=(--svaricap-lib "${SVAR_LIB}"); fi ;;
    *) echo "error: unknown varactor variant '$1'" >&2; exit 2 ;;
  esac
}

# ---- generate ---------------------------------------------------------------------------
generate() {
  local out="$1" spec name t v extra d port
  mkdir -p "${out}"
  : > "${out}/arms.txt"
  if [[ -z "${SVAR_LIB}" && -z "${PDK_ROOT:-}" && -z "${SG13G2_NGSPICE_MODELS:-}" ]]; then
    # shellcheck source=../../env.sh
    source "${SIM_DIR}/env.sh" >/dev/null
  fi
  for spec in "${ISF_ARMS[@]}"; do
    read -r name t v extra <<<"${spec}"
    d="${out}/${name}"; rm -rf "${d}"
    varactor_args "${v}"
    # shellcheck disable=SC2086  # extra: generator flags, word-split on purpose
    python3 "${GEN}" --grid "${UNITS}" "${d}" --nper "${NPER}" --only "${PROC}" "${t}" --nodeset \
      ${VARGS[@]+"${VARGS[@]}"} ${extra}
    # The batch-set names each member's directory after its request's stem: one stem per arm.
    # The copy stays beside the netlist it names (a relative path).
    cp "${d}/${PROC}_${t}C/request-isf-post79.json" "${d}/${PROC}_${t}C/${name}.json"
    echo "${name} isf ${t} ${v}" >> "${out}/arms.txt"
  done
  for v in "${NOISE_VARIANTS[@]}"; do for t in "${TEMPS[@]}"; do for port in "${PORTS[@]}"; do
    name="noise-${port}-${t}c-${v}"; d="${out}/${name}"; rm -rf "${d}"
    varactor_args "${v}"
    python3 "${GEN}" "${d}" --noise "${port}" --process "${PROC}" --temp "${t}" --nodeset ${VARGS[@]+"${VARGS[@]}"}
    cp "${d}/request-noise-${port}-${PROC}_${t}C.json" "${d}/${name}.json"
    echo "${name} noise ${t} ${v} ${port}" >> "${out}/arms.txt"
  done; done; done
  echo "wrote $(wc -l < "${out}/arms.txt") arms under ${out}"
}

requests() {  # requests <outdir>: one request path per arm, in arms.txt order
  local name rest kind t v
  while read -r name kind t v; do
    if [[ "${kind}" == "isf" ]]; then
      printf '%s/%s/%s_%sC/%s.json\n' "$1" "${name}" "${PROC}" "${t}" "${name}"
    else
      printf '%s/%s/%s.json\n' "$1" "${name}" "${name}"
    fi
  done < "$1/arms.txt"
}

klt_cmd() {  # the repo's pinned klt, never the host's
  # shellcheck source=../../../.github/scripts/klt-pin.sh
  source "${ROOT}/.github/scripts/klt-pin.sh"
  klt_pin_read; klt_pin_resolve
  KLT=("${KLT_CMD[@]}")
}

# ---- check: compose every arm's units, run nothing ----------------------------------------
check() {
  local out="$1" r
  klt_cmd
  while IFS= read -r r; do
    if ! "${KLT[@]}" sim --dry-run --format json "$r" > "${r%.json}.dry-run.json" 2> "${r%.json}.dry-run.stderr"; then
      echo "error: dry-run refused $r:" >&2; head -c 600 "${r%.json}.dry-run.stderr" >&2; echo >&2; exit 1
    fi
    printf '%s  %s units\n' "$(basename "${r%.json}")" "$(jq -r '.unit_count' "${r%.json}.dry-run.json")"
  done < <(requests "${out}")
}

# ---- submit: one batch-set, pinned klt, capacity wait -------------------------------------
submit() {
  local out="$1" reqs=()
  mapfile -t reqs < <(requests "${out}")
  [[ ${#reqs[@]} -gt 0 ]] || { echo "error: no arms under ${out}; run generate first" >&2; exit 2; }
  for r in "${reqs[@]}"; do [[ -f "$r" ]] || { echo "error: missing $r; run generate first" >&2; exit 2; }; done
  klt_cmd
  mkdir -p "${out}/run"
  echo "submitting ${#reqs[@]} requests to the batch fleet with: ${KLT[*]}"
  echo "started $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "${out}/run/submit.status"
  if "${KLT[@]}" sim --batch-set "${reqs[@]}" --max-in-flight "${MAX_IN_FLIGHT}" --capacity-retries 5 \
       --wait-for-capacity 600 -o "${out}/run" --format json > "${out}/run/batch-set.json" \
       2> "${out}/run/submit.stderr"; then
    echo "finished $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=0" >> "${out}/run/submit.status"
  else
    rc=$?
    echo "finished $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=${rc}" >> "${out}/run/submit.status"
    echo "error: batch-set exited ${rc}; see ${out}/run/submit.stderr" >&2; exit "${rc}"
  fi
}

# ---- collect: returned units -> the layout the reducer reads, plus sizes and failure lines ------
# For every ISF arm, OUTDIR/<arm>/<PROC>_<T>C/evidence -> its returned directory under OUTDIR/run/,
# and OUTDIR/<arm>/noise-<port> -> the noise arm of the same variant and temperature, which are the
# two places reduce_pn_grid.sh looks. Symbolic links: returned bytes are never copied or edited.
collect() {
  local out="$1" name kind t v port d member n=0 missing=0 members=()
  while read -r name kind t v port; do
    member="${out}/run/${name}"      # the fleet's result, else the local single-unit runs'
    if [[ ! -f "${member}/report.json" && -f "${out}/local/${name}/report.json" ]]; then
      member="${out}/local/${name}"; echo "from the local single-unit runs: ${name}"
    fi
    if [[ ! -f "${member}/report.json" ]]; then
      echo "not returned: ${name}"; missing=$((missing + 1)); continue
    fi
    members+=("${member}")
    if [[ "${kind}" == "isf" ]]; then
      d="${out}/${name}/${PROC}_${t}C/evidence"
      ln -sfn "$(realpath --relative-to="$(dirname "${d}")" "${member}")" "${d}"
      for port in "${PORTS[@]}"; do
        local nmember="${out}/run/noise-${port}-${t}c-${v}"
        [[ -f "${nmember}/report.json" || -f "${out}/local/noise-${port}-${t}c-${v}/report.json" ]] || continue
        [[ -f "${nmember}/report.json" ]] || nmember="${out}/local/noise-${port}-${t}c-${v}"
        ln -sfn "$(realpath --relative-to="${out}/${name}" "${nmember}")" "${out}/${name}/noise-${port}"
      done
    fi
    n=$((n + 1))
  done < "${out}/arms.txt"
  echo "${n} of $(wc -l < "${out}/arms.txt") arms returned under ${out}/run"
  [[ ${#members[@]} -gt 0 ]] || { echo "error: nothing returned" >&2; exit 1; }
  python3 "${HERE}/probe_units.py" sizes "${members[@]}" > "${out}/unit-sizes.csv"
  python3 "${HERE}/probe_units.py" failures "${members[@]}" > "${out}/failure-lines.txt"
  echo "wrote ${out}/unit-sizes.csv ($(tail -n +2 "${out}/unit-sizes.csv" | wc -l) units) and ${out}/failure-lines.txt"
  [[ ${missing} -eq 0 ]] || { echo "error: ${missing} arm(s) not returned" >&2; return 1; }
}

# ---- reduce: the existing per-corner reducer, per ISF arm, then the comparison ------------------
reduce() {
  local out="$1" name kind t v port rc=0
  while read -r name kind t v port; do
    [[ "${kind}" == "isf" ]] || continue
    [[ -f "${out}/${name}/${PROC}_${t}C/evidence/report.json" ]] || { echo "skip ${name}: nothing returned"; continue; }
    echo "=== ${name} ==="
    "${EXPERIMENT_DIR}/run_pn_sweep.sh" --reduce "${out}/${name}" || { echo "(reduce exited $? for ${name})"; rc=1; }
  done < "${out}/arms.txt"
  python3 "${HERE}/probe_units.py" table "${out}" | tee "${out}/summary.csv"
  return "${rc}"
}

# ---- local-noise: the twelve port-noise arms on this host's engine, one unit each ---------------
# Each arm is already a one-unit request. Each run's report (the local backend reports on stdout)
# is kept as OUTDIR/local/<arm>/report.json; collect prefers what the fleet returned under
# OUTDIR/run/ and falls back to these.
local_noise() {
  local out="$1" name kind t v port r rc=0
  klt_cmd
  [[ -n "${PDK_ROOT:-}" ]] || { echo "error: local runs need PDK_ROOT (sim/env.sh) for osdi_preload" >&2; exit 2; }
  while read -r name kind t v port; do
    [[ "${kind}" == "noise" ]] || continue
    r="${out}/${name}/${name}.json"
    if [[ -f "${out}/local/${name}/report.json" ]]; then echo "kept: local/${name}/report.json"; continue; fi
    echo "local single unit: ${name}"
    "${KLT[@]}" sim --backend local "$r" -o "${out}/local/${name}" --format json > "${out}/local/${name}.json" \
      2> "${out}/local/${name}.stderr" || echo "  klt exited $? (a non-pass unit is a result; see local/${name}.stderr)"
    # the local backend reports on stdout: keep it where the batch backend would have written it
    if [[ -s "${out}/local/${name}.json" ]] && jq -e '.corners' "${out}/local/${name}.json" >/dev/null 2>&1; then
      cp "${out}/local/${name}.json" "${out}/local/${name}/report.json"
    else
      echo "error: no report for ${name}" >&2; rc=2
    fi
  done < "${out}/arms.txt"
  return "${rc}"
}

# ---- local-isf: the ISF arms as SINGLE-UNIT runs on this host's engine --------------------------
# Each of an arm's six units is cut out as its own one-unit request (probe_units.py single-request)
# and run with `--backend local`, one after another. The six per-unit reports are then merged
# (probe_units.py merge-reports) into OUTDIR/local/<arm>/report.json -- the file the batch backend
# would have returned -- with the unit directories moved up beside it, so collect and the reducer
# read a local arm exactly like a fleet one. An arm whose merged report already exists is kept.
local_isf() {
  local out="$1" only="${2:-}" name kind t v port cdir req k dqd dqt u single slug reps=()
  klt_cmd
  [[ -n "${PDK_ROOT:-}" ]] || { echo "error: local runs need PDK_ROOT (sim/env.sh) for osdi_preload" >&2; exit 2; }
  while read -r name kind t v port; do
    [[ "${kind}" == "isf" ]] || continue
    [[ -z "${only}" || "${name}" == "${only}" ]] || continue
    [[ -f "${out}/local/${name}/report.json" ]] && { echo "kept: local/${name}/report.json"; continue; }
    cdir="${out}/${name}/${PROC}_${t}C"; req="${cdir}/${name}.json"
    rm -rf "${out}/local/${name}"; mkdir -p "${out}/local/${name}/_runs"; reps=()
    while read -r k dqd dqt; do
      single="${cdir}/single-${name}-u${k}.json"; u="${out}/local/${name}/_runs/u${k}"
      python3 "${HERE}/probe_units.py" single-request "${req}" "${single}" "${dqd}" "${dqt}"
      echo "$(date -u +%H:%M:%SZ) local single unit: ${name} dqd=${dqd} dqt=${dqt}"
      "${KLT[@]}" sim --backend local "${single}" -o "${u}" --format json > "${u}.json" 2> "${u}.stderr" \
        || echo "  klt exited $? (a non-pass unit is a result)"
      for slug in "${u}"/*/; do [[ -d "${slug}" ]] && mv "${slug}" "${out}/local/${name}/"; done
      reps+=("${u}.json")
      [[ -s "${u}.json" ]] || { echo "error: no report for ${name} unit ${k}" >&2; exit 2; }
    done < <(python3 "${HERE}/probe_units.py" rows "${req}")
    python3 "${HERE}/probe_units.py" merge-reports "${out}/local/${name}" "${reps[@]}"
  done < "${out}/arms.txt"
}

case "${1:-}" in
  generate) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; generate "$2" ;;
  check) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; check "$2" ;;
  submit) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; submit "$2" ;;
  local-noise) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; local_noise "$2" ;;
  local-isf) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; local_isf "$2" "${3:-}" ;;
  collect) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; collect "$2" ;;
  reduce) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; reduce "$2" ;;
  -h | --help) usage ;;
  *) usage >&2; exit 2 ;;
esac
