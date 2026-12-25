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
#   run_bench.sh probe WORKDIR     a pre-flight on this host's engine: TWO one-unit requests, nothing more
#   run_bench.sh submit WORKDIR    submit; the returned tree lands in WORKDIR/run
#   run_bench.sh attach WORKDIR    wait on the jobs `submit` launched, by job id; launches nothing
#   run_bench.sh collect WORKDIR   WORKDIR/run and WORKDIR/probe -> a new record under records/
#
# The probe is the host rule's single-corner debug probe and nothing wider: each request is the bench's own deck
# with ONE bias (DR006_PROBE_VCTRL, 1.65 V, the one source value at which a unit per connection pairs by device
# state, since 3.3 - 1.65 = 1.65), run with `--backend local`, strictly one after another. It shows the deck runs
# on the real model before a submit, and the record keeps it under local-probe/, labelled as this host's engine.
# No verdict reads it. The substrate-connected unit needs its few minutes of source stepping, as on the fleet.
# A job the fleet accepts but cannot give an instance within the capacity wait comes back `not_launched`
# and stays queued. `attach` is the way back to such a job: it re-reads the same job (the ids are in
# WORKDIR/run/set-manifest.json) and waits for it to finish. It never submits again, because a second
# submit of the same request is a second launch reservation on the same shared budget.
#
# Knobs: DR006_MAX_IN_FLIGHT (2), DR006_CAPACITY_WAIT_S (600). Needs PDK_ROOT only for `check`
# (sim/env.sh resolves it).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/../.." && pwd)"
SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
ROOT="$(cd "${SIM_DIR}/.." && pwd)"
readonly CONNECTIONS=(substrate tied)
PROBE_VCTRL="${DR006_PROBE_VCTRL:-1.65}"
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

probe() {
  local work="$1" c rc=0
  klt_cmd
  [[ -n "${PDK_ROOT:-}" ]] || { echo "run_bench.sh: the probe needs PDK_ROOT for osdi_preload (source sim/env.sh)" >&2; return 2; }
  for c in "${CONNECTIONS[@]}"; do
    mkdir -p "${work}/probe/${c}"
    cp "${HERE}/body-${c}.spice" "${work}/probe/${c}/"
    cp "${HERE}/svar_overlay.spice" "${work}/probe/${c}/"
    if ! jq -e --argjson v "${PROBE_VCTRL}" 'any(.corners.supply_v.vct[]; . == $v)' "${HERE}/request-${c}.json" > /dev/null; then
      echo "run_bench.sh: DR006_PROBE_VCTRL=${PROBE_VCTRL} is not one of the bench's biases" >&2
      return 2
    fi
    jq --argjson v "${PROBE_VCTRL}" '.corners.supply_v.vct = [$v]' "${HERE}/request-${c}.json" > "${work}/probe/${c}/request.json"
    rc=0
    "${KLT[@]}" sim --backend local --format json "${work}/probe/${c}/request.json"         -o "${work}/probe/${c}/out" > "${work}/probe/${c}/stdout.json" 2> "${work}/probe/${c}/stderr.log" || rc=$?
    mv "${work}/probe/${c}/stdout.json" "${work}/probe/${c}/report.json"
    echo "probe ${c}: one unit at ${PROBE_VCTRL} V, klt sim exit ${rc}"
  done
  return 0
}

attach() {
  local work="$1" c id rc total=0
  klt_cmd
  for c in "${CONNECTIONS[@]}"; do
    id="$(jq -r --arg r "${HERE}/request-${c}.json" '.requests[] | select(.request == $r) | .job_ids[0]' "${work}/run/set-manifest.json")"
    [[ -n "${id}" && "${id}" != "null" ]] || { echo "run_bench.sh: no job id for ${c} in ${work}/run/set-manifest.json" >&2; return 2; }
    mkdir -p "${work}/run/${c}"
    rc=0
    "${KLT[@]}" sim --attach "${id}" --backend batch --format json "${HERE}/request-${c}.json" \
        -o "${work}/run/${c}" > "${work}/run/${c}/attach.json" 2> "${work}/run/${c}/attach.stderr" || rc=$?
    # the report is the stdout that has the corners; an error envelope is kept beside it, not as it
    if jq -e '.corners' "${work}/run/${c}/attach.json" > /dev/null 2>&1; then
      mv "${work}/run/${c}/attach.json" "${work}/run/${c}/report.json"
    fi
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${c}: job ${id}, attach exit ${rc}" >> "${work}/run/attach.status"
    total=$((total + rc))
  done
  cat "${work}/run/attach.status"
  return $((total > 0))
}

collect() {
  local work="$1" rid rec c unit archive reduced=0
  rid="$(reserve_record_id "${ROOT}" "${EXPERIMENT_DIR}")" || { echo "run_bench.sh: no record id; nothing written" >&2; return 1; }
  rec="${EXPERIMENT_DIR}/records/${rid}"
  mkdir "${rec}" "${rec}/decks" "${rec}/reports" "${rec}/fleet"
  cp "${work}/run/submit.status" "${work}/run/batch-set.json" "${work}/run/set-manifest.json" "${rec}/fleet/"
  [[ ! -s "${work}/run/submit.stderr" ]] || cp "${work}/run/submit.stderr" "${rec}/fleet/"
  [[ ! -s "${work}/run/attach.status" ]] || cp "${work}/run/attach.status" "${rec}/fleet/"
  for c in "${CONNECTIONS[@]}"; do
    [[ ! -s "${work}/run/${c}/attach.stderr" ]] || cp "${work}/run/${c}/attach.stderr" "${rec}/fleet/${c}.attach.stderr"
  done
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
  # the pre-flight probe, if one was run: this host's engine, one bias per connection
  if [[ -d "${work}/probe" ]]; then
    mkdir "${rec}/local-probe"
    for c in "${CONNECTIONS[@]}"; do
      [[ ! -s "${work}/probe/${c}/report.json" ]] || cp "${work}/probe/${c}/report.json" "${rec}/local-probe/${c}.json"
      [[ ! -s "${work}/probe/${c}/stderr.log" ]] || cp "${work}/probe/${c}/stderr.log" "${rec}/local-probe/${c}.stderr.log"
      for unit in "${work}/probe/${c}/out"/mos_tt_*; do
        [[ -d "${unit}" ]] || continue
        cp "${unit}/corner.cir" "${rec}/local-probe/${c}.corner.cir"
        cp "${unit}/ngspice.log" "${rec}/local-probe/${c}.ngspice.log"
      done
    done
  fi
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
  probe) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; probe "$2" ;;
  submit) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; submit "$2" ;;
  attach) [[ -n "${2:-}" ]] || { usage >&2; exit 2; }; attach "$2" ;;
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
