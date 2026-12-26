#!/usr/bin/env bash
# Cold-start:  sim/varactor-characterization/klt-sim/dr006-device-bench/run_bench.sh
#
# The DR-006 device bench (issue #637) end to end, one command, no arguments:
#
#   1. generate   gen_requests.py rewrites the decks and the three requests, then refuses any deck that is not
#                 the bench (stage 3's own check_decks.py: the sanctioned overlay card, and nothing else)
#   2. submit     the three requests to the Spot batch fleet in ONE `klt sim --batch-set`, through the repo's
#                 pinned klt (.github/klt-version), --wait-for-capacity 600. Every unit runs there: this host is
#                 not a simulation box, and no ngspice is launched here.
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
#   run_bench.sh check             `klt sim --dry-run` on every request: composes the units, runs nothing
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
#
# A job the fleet accepts but cannot give an instance within the capacity wait comes back `not_launched`
# and stays queued. `attach` is the way back to such a job: it re-reads the same job (the ids are in
# WORKDIR/run/set-manifest.json) and waits for it to finish. It never submits again, because a second
# submit of the same request is a second launch reservation on the same shared budget.
#
# Knobs: DR006_MAX_IN_FLIGHT (3), DR006_CAPACITY_WAIT_S (600). Needs PDK_ROOT for `check` and `probe`
# (sim/env.sh resolves it).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/../.." && pwd)"
SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
ROOT="$(cd "${SIM_DIR}/.." && pwd)"
readonly REQUESTS=(substrate-a substrate-b tied)
readonly PROBE_REQUESTS=(substrate-a tied)
EXPERIMENT="$(basename "${EXPERIMENT_DIR}")"
readonly EXPERIMENT
MAX_IN_FLIGHT="${DR006_MAX_IN_FLIGHT:-3}"
CAPACITY_WAIT_S="${DR006_CAPACITY_WAIT_S:-600}"
PROBE_VCTRL="${DR006_PROBE_VCTRL:-1.65}"
# shellcheck source=../../../lib.sh
source "${SIM_DIR}/lib.sh"     # reserve_record_id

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
  for r in "${REQUESTS[@]}"; do
    if "${KLT[@]}" sim --dry-run --format json "${HERE}/request-${r}.json" > "${tmp}/${r}.json" 2> "${tmp}/${r}.err"; then
      printf '%s: %s units, %s\n' "${r}" "$(jq -r '.unit_count' "${tmp}/${r}.json")" "$(jq -r '.status' "${tmp}/${r}.json")"
    else
      rc=$?
      head -c 600 "${tmp}/${r}.err" >&2
      break
    fi
  done
  rm -rf "${tmp}"
  return "${rc}"
}

probe() {
  local work="$1" r c dir rc total=0
  klt_cmd
  [[ -n "${PDK_ROOT:-}" ]] || { echo "run_bench.sh: the probe needs PDK_ROOT for osdi_preload (source sim/env.sh)" >&2; return 2; }
  for r in "${PROBE_REQUESTS[@]}"; do
    if ! jq -e --argjson v "${PROBE_VCTRL}" 'any(.corners.supply_v.vct[]; . == $v)' "${HERE}/request-${r}.json" > /dev/null; then
      echo "run_bench.sh: DR006_PROBE_VCTRL=${PROBE_VCTRL} is not a bias of request-${r}.json" >&2
      return 2
    fi
    dir="${work}/probe/${r}"
    mkdir -p "${dir}"
    c="${r%%-*}"   # substrate-a -> substrate
    cp "${HERE}/body-${c}.spice" "${HERE}/svar_overlay.spice" "${dir}/"
    jq --argjson v "${PROBE_VCTRL}" '.corners.supply_v.vct = [$v]' "${HERE}/request-${r}.json" > "${dir}/request.json"
    rc=0
    if "${KLT[@]}" sim --backend local --format json "${dir}/request.json" \
        -o "${dir}/out" > "${dir}/result.json" 2> "${dir}/stderr.log"; then
      mv "${dir}/result.json" "${dir}/report.json"
    else
      rc=$?
      rm -f "${dir}/report.json"
      if [[ "${total}" -eq 0 ]]; then
        total="${rc}"
      fi
    fi
    echo "probe ${r}: one unit at ${PROBE_VCTRL} V, klt sim exit ${rc}"
  done
  return "${total}"
}

submit() {
  local work="$1" r rc=0
  local -a files=()
  klt_cmd
  mkdir -p "${work}"
  work="$(cd "${work}" && pwd)"
  # A work directory owns one submission. A retry must not overwrite its inputs or reports.
  mkdir "${work}/run"
  mkdir "${work}/inputs"
  cp "${HERE}"/body-{substrate,tied}.spice "${HERE}/svar_overlay.spice" "${work}/inputs/"
  for r in "${REQUESTS[@]}"; do
    cp "${HERE}/request-${r}.json" "${work}/inputs/"
    files+=("${work}/inputs/request-${r}.json")
  done
  python3 -I -B "${HERE}/gen_requests.py" --out "${work}/inputs" --check
  echo "submitting ${#files[@]} requests to the batch fleet with: ${KLT[*]}"
  echo "started $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "${work}/run/submit.status"
  "${KLT[@]}" sim --batch-set "${files[@]}" \
      --max-in-flight "${MAX_IN_FLIGHT}" --wait-for-capacity "${CAPACITY_WAIT_S}" \
      -o "${work}/run" --format json > "${work}/run/batch-set.json" 2> "${work}/run/submit.stderr" || rc=$?
  echo "finished $(date -u +%Y-%m-%dT%H:%M:%SZ) exit=${rc}" >> "${work}/run/submit.status"
  echo "batch-set exit ${rc}: ${work}/run/submit.status"
  return 0   # the collection records what came back; a refused or failed submit is a result too
}

# Resolve a member by its submitted filename. klt's paths may name the submitting host.
member_field() {
  local manifest="$1" request="$2" field="$3"
  jq -er --arg request "${request}" --arg field "${field}" '
    [.requests[] | select((.request | split("/") | last) == $request)] |
    if length != 1 then error("expected one manifest entry for " + $request)
    elif $field == "dir" then .[0].dir | split("/") | last | select(test("^[[:alnum:]_-][[:alnum:]_.-]*$"))
    else .[0].job_ids | select(length == 1) | .[0] | strings | select(length > 0) end' "${manifest}"
}

attach() {
  local work="$1" request file dir id rc total=0
  klt_cmd
  [[ -d "${work}/inputs" ]] || { echo "missing submit-time snapshot: ${work}/inputs" >&2; return 1; }
  for request in "${work}"/inputs/request-*.json; do
    file="$(basename "${request}")"
    dir="$(member_field "${work}/run/set-manifest.json" "${file}" dir)" || {
      echo "run_bench.sh: no unique member directory for ${file}" >&2
      total=1
      continue
    }
    dir="${work}/run/${dir}"
    id="$(member_field "${work}/run/set-manifest.json" "${file}" job_id)" || {
      echo "run_bench.sh: no job id for ${file}" >&2
      total=1
      continue
    }
    mkdir -p "${dir}"
    rc=0
    "${KLT[@]}" sim --attach "${id}" --backend batch --format json "${request}" \
        -o "${dir}" > "${dir}/attach.json" 2> "${dir}/attach.stderr" || rc=$?
    # the report is the stdout that has the corners; an error envelope is kept beside it, not as it
    if jq -e '.corners' "${dir}/attach.json" > /dev/null 2>&1; then
      mv "${dir}/attach.json" "${dir}/report.json"
    fi
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) ${file}: job ${id}, attach exit ${rc}" >> "${work}/run/attach.status"
    total=$((total + rc))
  done
  [[ ! -f "${work}/run/attach.status" ]] || cat "${work}/run/attach.status"
  return $((total > 0))
}

archive_directory() {
  (cd "$1" && find . -type f | LC_ALL=C sort \
      | tar --mtime='1970-01-01 00:00:00Z' --owner=0 --group=0 --numeric-owner \
            --no-recursion -T - -cf - | gzip -n) > "$2"
}

collect() {
  local work rid stage rec request file r dir unit archive reduced=0
  local -a archives=()
  work="$(cd "$1" && pwd)"
  [[ -d "${work}/inputs" ]] || { echo "missing submit-time snapshot: ${work}/inputs" >&2; return 1; }
  rid="$(reserve_record_id "${ROOT}" "${EXPERIMENT_DIR}")" || return 1
  # Keep incomplete collections beside their raw inputs until the artifact store acknowledges the bytes.
  stage="${work}/collect-${rid}"
  rec="${stage}/record"
  mkdir "${stage}" "${rec}" "${rec}/reports" "${rec}/fleet"
  cp -R "${work}/inputs" "${rec}/decks"
  cp "${work}/run/submit.status" "${work}/run/batch-set.json" "${rec}/fleet/"
  for file in set-manifest.json submit.stderr attach.status; do
    [[ ! -s "${work}/run/${file}" ]] || cp "${work}/run/${file}" "${rec}/fleet/"
  done
  for request in "${rec}"/decks/request-*.json; do
    file="$(basename "${request}")"
    r="${file#request-}"
    r="${r%.json}"
    # A submission refused before dispatch may have no manifest or report.
    [[ -f "${rec}/fleet/set-manifest.json" ]] || continue
    dir="$(member_field "${rec}/fleet/set-manifest.json" "${file}" dir)" || {
      echo "run_bench.sh: no unique member directory for ${file}" >&2
      continue
    }
    dir="${work}/run/${dir}"
    if [[ -s "${dir}/report.json" ]]; then
      cp "${dir}/report.json" "${rec}/reports/${r}.json"
      # record_currency pairs reports/<name>.json with decks/<name>.spice.
      cp "${rec}/decks/body-${r%%-*}.spice" "${rec}/decks/${r}.spice"
    else
      echo "not returned: ${file}" >&2
      [[ ! -s "${dir}/attach.stderr" ]] || cp "${dir}/attach.stderr" "${rec}/fleet/${r}.attach.stderr"
    fi
    for unit in "${dir}"/mos_tt_*; do
      [[ -d "${unit}" ]] || continue
      archive="${stage}/${r}__$(basename "${unit}").out.tar.gz"
      archive_directory "${unit}" "${archive}"
      archives+=("${archive}")
    done
  done
  python3 -I -B "${HERE}/reduce_bench.py" "${rec}" --probe-dir "${work}/probe" || reduced=$?
  [[ -s "${rec}/summary.md" ]] || { echo "run_bench.sh: reduction failed in ${rec}" >&2; return 1; }
  if [[ -d "${rec}/local-probe" ]]; then
    archive="${stage}/local-probe.out.tar.gz"
    archive_directory "${work}/probe" "${archive}"
    archives+=("${archive}")
  fi
  if [[ ${#archives[@]} -gt 0 ]]; then
    "${SIM_DIR}/store-evidence.sh" "${EXPERIMENT}" "${rid}" "${archives[@]}" || return 1
  fi
  mv "${rec}" "${EXPERIMENT_DIR}/records/${rid}"
  echo "record: ${EXPERIMENT_DIR#"${ROOT}"/}/records/${rid}"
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
