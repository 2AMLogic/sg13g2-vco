#!/usr/bin/env bash
# Cold-start:  sim/varactor-characterization/klt-sim/dr006-device-bench/run_bench.sh
#
# The DR-006 device bench (issue #637) end to end, one command, no arguments:
#
#   1. generate   gen_requests.py rewrites the decks and the two requests, then refuses any deck that is not
#                 the bench (stage 3's own check_decks.py: the sanctioned overlay card, and nothing else)
#   2. submit     both requests to the Spot batch fleet in ONE `klt sim --batch-set`, through the repo's pinned
#                 klt (.github/klt-version), --wait-for-capacity 600. Every unit runs there: this host is not a
#                 simulation box, and no ngspice is launched here.
#   3. collect    what the fleet returned goes under records/<record id>/ (append-only): the reports, the decks
#                 and requests they ran, the submit log, and reduce_bench.py's tables; the raw unit directories
#                 (corner decks, ngspice logs) go to the fleet artifact store (sim/store-evidence.sh).
#
# The record is collected whatever the fleet did. A unit the fleet did not run, or ran without a value, is a
# missing point: reduce_bench.py lists it in missing.csv and the cells it touches stay `open`. The script then
# exits 1, with the record written. Nothing is re-run locally to fill a gap.
#
# Steps, to run it by hand:
#   run_bench.sh generate          rewrite and check the decks and requests (no SPICE, no fleet)
#   run_bench.sh check             `klt sim --dry-run` on both requests: composes the units, runs nothing
#   run_bench.sh submit WORKDIR    submit; the returned tree lands in WORKDIR/run
#   run_bench.sh collect WORKDIR   WORKDIR/run -> a new record under records/
#
# Knobs: DR006_MAX_IN_FLIGHT (2), DR006_CAPACITY_WAIT_S (600). Needs PDK_ROOT only for `check`
# (sim/env.sh resolves it).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/../.." && pwd)"
SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
ROOT="$(cd "${SIM_DIR}/.." && pwd)"
readonly CONNECTIONS=(substrate tied)
EXPERIMENT="$(basename "${EXPERIMENT_DIR}")"
readonly EXPERIMENT
MAX_IN_FLIGHT="${DR006_MAX_IN_FLIGHT:-2}"
CAPACITY_WAIT_S="${DR006_CAPACITY_WAIT_S:-600}"
# shellcheck source=../../../lib.sh
source "${SIM_DIR}/lib.sh"     # reserve_record_id, sha256_of

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'; }

klt_cmd() {  # the repo's pinned klt, never whatever is on PATH
  # shellcheck source=../../../../.github/scripts/klt-pin.sh
  source "${ROOT}/.github/scripts/klt-pin.sh"
  klt_pin_read
  klt_pin_resolve
  KLT=("${KLT_CMD[@]}")
}

generate() {
  python3 -I -B "${HERE}/gen_requests.py"
}

check() {
  local r tmp rc=0
  klt_cmd
  tmp="$(mktemp -d)"
  for r in "${CONNECTIONS[@]}"; do
    if ! "${KLT[@]}" sim --dry-run --format json "${HERE}/request-${r}.json" > "${tmp}/${r}.json" 2> "${tmp}/${r}.err"; then
      rc=$?
      head -c 600 "${tmp}/${r}.err" >&2
      break
    fi
    printf '%s: %s units, %s\n' "${r}" "$(jq -r '.unit_count' "${tmp}/${r}.json")" "$(jq -r '.status' "${tmp}/${r}.json")"
  done
  rm -rf "${tmp}"
  return "${rc}"
}

submit() {
  local work="$1" rc=0
  klt_cmd
  mkdir -p "${work}/run"
  echo "submitting ${#CONNECTIONS[@]} requests to the batch fleet with: ${KLT[*]}"
  echo "started $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "${work}/run/submit.status"
  "${KLT[@]}" sim --batch-set "${HERE}/request-substrate.json" "${HERE}/request-tied.json" \
      --max-in-flight "${MAX_IN_FLIGHT}" --wait-for-capacity "${CAPACITY_WAIT_S}" \
      -o "${work}/run" --format json > "${work}/run/batch-set.json" 2> "${work}/run/submit.stderr" || rc=$?
  echo "finished $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=${rc}" >> "${work}/run/submit.status"
  echo "batch-set exit ${rc}: ${work}/run/submit.status"
  return 0   # the collection records what came back; a refused or failed submit is a result too
}

collect() {
  local work="$1" rid rec c unit archive reduced=0
  rid="$(reserve_record_id "${ROOT}" "${EXPERIMENT_DIR}")" || { echo "run_bench.sh: no record id; nothing written" >&2; return 1; }
  rec="${EXPERIMENT_DIR}/records/${rid}"
  mkdir "${rec}" "${rec}/decks" "${rec}/reports" "${rec}/fleet"
  cp "${work}/run/submit.status" "${work}/run/batch-set.json" "${rec}/fleet/"
  [[ ! -s "${work}/run/submit.stderr" ]] || cp "${work}/run/submit.stderr" "${rec}/fleet/"
  # the inputs by name, as the requests ran them: each deck, its request, and the deck-local overlay
  cp "${HERE}/svar_overlay.spice" "${rec}/decks/svar_overlay.spice"
  for c in "${CONNECTIONS[@]}"; do
    cp "${HERE}/body-${c}.spice" "${rec}/decks/${c}.spice"
    cp "${HERE}/request-${c}.json" "${rec}/decks/${c}.request.json"
    if [[ -s "${work}/run/${c}/report.json" ]]; then
      cp "${work}/run/${c}/report.json" "${rec}/reports/${c}.json"
    else
      echo "not returned: ${c}" >&2
    fi
  done
  python3 -I -B "${HERE}/reduce_bench.py" "${rec}" || reduced=$?

  # the raw unit directories, one deterministic archive each, to the fleet artifact store
  local -a archives=()
  while IFS= read -r unit; do
    archive="${work}/$(basename "$(dirname "${unit}")")__$(basename "${unit}").out.tar.gz"
    (cd "${unit}" && find . -type f | LC_ALL=C sort \
        | tar --mtime='1970-01-01 00:00:00Z' --owner=0 --group=0 --numeric-owner \
              --no-recursion -T - -cf - | gzip -n > "${archive}")
    archives+=("${archive}")
  done < <(find "${work}/run" -mindepth 2 -maxdepth 2 -type d -name 'mos_tt_*' | LC_ALL=C sort)
  if [[ ${#archives[@]} -eq 0 ]]; then
    echo "run_bench.sh: no unit directory came back; nothing to store"
  else
    "${SIM_DIR}/store-evidence.sh" "${EXPERIMENT}" "${rid}" "${archives[@]}" \
      || { echo "run_bench.sh: evidence store failed; the record stands without a manifest" >&2; return 1; }
  fi
  echo "record: ${rec#"${ROOT}"/}"
  # a record with a missing point is written in full; the exit code says so
  return "${reduced}"
}

case "${1:-all}" in
  generate) generate ;;
  check) check ;;
  submit) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; submit "$2" ;;
  collect) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; collect "$2" ;;
  all)
    generate
    work="${ROOT}/sim/build/${EXPERIMENT}/dr006-device-bench-$(date -u +%Y%m%dT%H%M%SZ)-$$"
    mkdir -p "${work}"
    submit "${work}"
    collect "${work}"
    ;;
  -h | --help) usage ;;
  *) usage >&2; exit 2 ;;
esac
