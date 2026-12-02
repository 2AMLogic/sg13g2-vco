# Source me:  source "${HERE}/../_ab-runner.sh"
#
# Shared reservation, request generation, batch submission, collection-health
# tracking and evidence-store flow for the passive-tank A/B runners
# (sim/bn-substrate-tank/run_tank_ab.sh, sim/tank-stub-load/run_stub_ab.sh).
# See issue #509.
#
# Sourced, not executed (no shebang); Bash-3.2 clean like sim/lib.sh.
# shellcheck shell=bash

# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

# run_ab_experiment <exp_dir> <prog> <env_prefix> <default_klt> [cap_arg ...]
#
# Run one A/B experiment end-to-end:
#   1. Validate <env_prefix>_LABEL and reserve a unique record id via
#      reserve_record_id (sim/lib.sh).
#   2. Generate per-unit requests via <env_prefix>_MAKE_REQUESTS
#      (default: <exp_dir>/make_requests.py) with <env_prefix>_ARGS.
#   3. For each generated unit (<work>/<variant>/<point>/request.json), copy
#      the three retained inputs (tank.spice, request.json, cell.json) and
#      submit via <env_prefix>_KLT (default: <default_klt>, word-split):
#        <klt...> sim request.json --backend batch [cap_arg...] --format json -o out
#      Each [cap_arg] is forwarded as a separate shell argument.
#   4. After all units are attempted, fail on an empty inventory or any
#      collection failure (copy failure, nonzero client exit, or empty report).
#      A device-model failure inside a nonempty exit-0 report is NOT a
#      collection failure; analyzers judge report content.
#   5. Pack each unit's raw outputs (<unit>/out/*) into a deterministic
#      .out.tar.gz archive and store them via <env_prefix>_STORE
#      (default: sim/store-evidence.sh). Fail closed on any pack/store error.
run_ab_experiment() {
  local exp_dir="$1" prog="$2" env_prefix="$3" default_klt="$4"
  shift 4
  local -a cap_args=()
  if [[ $# -gt 0 ]]; then
    cap_args=("$@")
  fi

  local repo_root experiment
  repo_root="$(cd "${exp_dir}/../.." && pwd)" || return 1
  experiment="$(basename "${exp_dir}")"

  local label_var="${env_prefix}_LABEL"
  local make_var="${env_prefix}_MAKE_REQUESTS"
  local args_var="${env_prefix}_ARGS"
  local klt_var="${env_prefix}_KLT"
  local store_var="${env_prefix}_STORE"

  local label="${!label_var:-}"
  local make_requests="${!make_var:-${exp_dir}/make_requests.py}"
  local args_str="${!args_var:-}"
  local klt_spec="${!klt_var:-${default_klt}}"
  local store="${!store_var:-${exp_dir}/../store-evidence.sh}"

  if [[ -n "${label}" ]] && { [[ ! "${label}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || [[ "${label}" == *..* ]]; }; then
    echo "${prog}: invalid ${label_var} '${label}' (allowed: [A-Za-z0-9._-], no leading . or -, no '..')" >&2
    return 2
  fi

  local rid stamp rec work
  rid="$(reserve_record_id "${repo_root}" "${exp_dir}")" || {
    echo "${prog}: record id reservation failed; nothing written, nothing submitted" >&2
    return 1
  }
  stamp="${rid}${label:+-${label}}"
  rec="${exp_dir}/records/${stamp}"
  work="${repo_root}/sim/build/${experiment}/${stamp}"

  # Exclusive creation: the reserved id makes these paths ours alone; refuse to
  # write into anything that already exists.
  mkdir -p "${exp_dir}/records" "${repo_root}/sim/build/${experiment}" || return 1
  mkdir "${rec}" "${work}" || {
    echo "${prog}: ${rec} or ${work} already exists; refusing to reuse" >&2
    return 1
  }
  mkdir "${rec}/reports" "${rec}/decks" || return 1

  local -a make_args=() gen_cmd=(python3 -I "${make_requests}" "${work}")
  if [[ -n "${args_str}" ]]; then
    read -ra make_args <<< "${args_str}"
    if [[ "${#make_args[@]}" -gt 0 ]]; then
      gen_cmd+=("${make_args[@]}")
    fi
  fi
  "${gen_cmd[@]}" >/dev/null || { echo "request generation failed" >&2; return 1; }

  local -a klt_cmd=()
  read -ra klt_cmd <<< "${klt_spec}"
  if [[ "${#klt_cmd[@]}" -eq 0 ]]; then
    echo "${prog}: empty client command (${klt_var})" >&2
    return 1
  fi
  local -a sim_cmd=("${klt_cmd[@]}" sim request.json --backend batch)
  if [[ "${#cap_args[@]}" -gt 0 ]]; then
    sim_cmd+=("${cap_args[@]}")
  fi
  sim_cmd+=(--format json -o out)

  export KLT_SIM_BACKEND=batch
  local fails=0 units=0
  local -a reqs=()
  shopt -s nullglob
  reqs=("${work}"/*/*/request.json)
  shopt -u nullglob

  local req d v p copied pair rc
  if [[ "${#reqs[@]}" -gt 0 ]]; then
    for req in "${reqs[@]}"; do
      units=$((units + 1))
      d="$(dirname "${req}")"
      v="$(basename "$(dirname "${d}")")"
      p="$(basename "${d}")"
      echo "== ${v}/${p}"
      copied=1
      for pair in "tank.spice:spice" "request.json:request.json" "cell.json:cell.json"; do
        cp "${d}/${pair%%:*}" "${rec}/decks/${v}__${p}.${pair#*:}" || copied=0
      done
      if [[ "${copied}" -ne 1 ]]; then
        echo "   INPUT COPY FAILED: not submitted" >&2
        fails=$((fails + 1))
        continue
      fi
      (cd "${d}" && "${sim_cmd[@]}" > "${rec}/reports/${v}__${p}.json" 2> "${rec}/reports/${v}__${p}.err")
      rc=$?
      if [[ "${rc}" -ne 0 ]]; then
        echo "   CLIENT FAILED (exit ${rc}); diagnostics kept in reports/${v}__${p}.{json,err}" >&2
        fails=$((fails + 1))
      elif [[ ! -s "${rec}/reports/${v}__${p}.json" ]]; then
        echo "   NO REPORT" >&2
        fails=$((fails + 1))
      fi
    done
  fi

  echo "${rec}"
  echo "units: ${units}"
  echo "collection failures: ${fails}"
  if [[ "${units}" -eq 0 ]]; then
    echo "${prog}: empty request inventory; nothing collected" >&2
    return 1
  fi
  [[ "${fails}" -eq 0 ]] || return 1

  # After a clean collection each unit's raw outputs (<unit>/out/*) are packed
  # into one reproducible archive and the archives go to the fleet artifact
  # store; only the manifest is committed (sim/store-evidence.sh, fail closed,
  # no fallback to committing bytes).
  local -a archives=()
  local od ud ar
  while IFS= read -r od; do
    ud="$(dirname "${od}")"
    ar="${work}/$(basename "$(dirname "${ud}")")__$(basename "${ud}").out.tar.gz"
    (set -o pipefail; cd "${od}" && find . -type f | LC_ALL=C sort \
        | tar --mtime='1970-01-01 00:00:00Z' --owner=0 --group=0 --numeric-owner \
              --no-recursion -T - -cf - | gzip -n > "${ar}") \
      && [[ -s "${ar}" ]] \
      || { echo "${prog}: packing ${od} failed; nothing stored" >&2; return 1; }
    archives+=("${ar}")
  done < <(find "${work}" -mindepth 3 -maxdepth 3 -type d -name out | LC_ALL=C sort)

  if [[ "${#archives[@]}" -eq 0 ]]; then
    echo "${prog}: no raw outputs under ${work}/*/*/out; nothing to store" >&2
  else
    "${store}" "${experiment}" "${stamp}" "${archives[@]}" \
      || { echo "${prog}: evidence store failed; no manifest written, nothing committed" >&2; return 1; }
  fi
}
