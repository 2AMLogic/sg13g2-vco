#!/usr/bin/env bash
# Run the paired card-shift probe (issue #628) with the local klt backend and keep its reports.
#
#   PDK_ROOT=/path/to/open_pdks sim/oscillator-core/klt-sim/supply-stage3/overlay-shift-probe/run_probe.sh [OUTDIR]
#
# OUTDIR defaults to reports/ beside this script and must not exist (evidence is append-only). Every request-*.json
# gen_probe.py wrote is run with the pinned klt (.github/klt-version) on `local-parallel`, two single-threaded ngspice
# workers: 18 requests, 108 units, about 15 s per unit on a loaded shared host. The fleet is not used: the stage-3
# submission is blocked on its engine pin (#595) and the probe is small. Each request leaves
#   <OUTDIR>/<request>/report.json     the klt report: every unit's seven measurements, the engine build (binary
#                                      sha256), the PDK release and the digests of the deck closure it ran
#   <OUTDIR>/<request>/<unit>/         the corner deck and ngspice log, for the declared sample only (below): the
#                                      four units that are the stage-2 fleet run's retained sample units, and the
#                                      same four points on the overlay card
#   <OUTDIR>/stderr.log               klt's stderr per request
# reduce_probe.py then writes units.csv, shift.csv and known-answer.csv from the reports.
set -euo pipefail
cd "$(dirname "$0")"
: "${PDK_ROOT:?run_probe.sh: set PDK_ROOT to an IHP-Open-PDK install (the parent directory of ihp-sg13g2)}"
OUT="${1:-reports}"
[[ -e "${OUT}" ]] && { echo "error: ${OUT} already exists; evidence is append-only" >&2; exit 2; }
REPO="$(git rev-parse --show-toplevel)"
VERSION="$(cat "${REPO}/.github/klt-version")"
readonly SAMPLE="pdk-FAST-2p970/default_0p000V_n40C pdk-TYP-3p630/default_1p650V_27C rd125-FAST-3p630/default_1p650V_125C rd125-TYP-2p970/default_3p300V_125C overlay-FAST-2p970/default_0p000V_n40C overlay-TYP-3p630/default_1p650V_27C overlay-FAST-3p630/default_1p650V_125C overlay-TYP-2p970/default_3p300V_125C"
export KLT_SIM_MAX_WORKERS=2
mkdir -p "${OUT}"
for req in request-*.json; do
  name="${req#request-}"; name="${name%.json}"
  mkdir -p "${OUT}/${name}"
  echo "${name}"
  uvx --from "klayout-tools==${VERSION}" klt sim "${req}" --backend local-parallel --max-workers 2 \
      -o "${OUT}/${name}" --format json > "${OUT}/${name}/report.json" 2> "${OUT}/${name}/stderr.log" \
      || echo "${name}: klt sim exited $?" >> "${OUT}/failures.txt"
  for unit in "${OUT}/${name}"/default_*/; do
    keep=0
    for sample in ${SAMPLE}; do [[ "${sample}" == "${name}/$(basename "${unit}")" ]] && keep=1; done
    [[ ${keep} -eq 1 ]] || rm -rf "${unit}"
  done
done
python3 -I reduce_probe.py "${OUT}"
