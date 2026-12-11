#!/usr/bin/env bash
# Grade the row-6 startup-margin ladders the batch fleet ran as deck-list units
# (issue #50). No simulator runs here: klt-sim/margin-decks/gen_decks.py renders
# the committed testbench/tb_vco_core_margin.spice.tmpl per corner, the fleet
# runs each deck and returns its per-rung traces, and this script reads those
# traces with the SAME extractor and the SAME bracket as the local bench --
# sim/lib.sh's osc_metrics and osc_bench.sh's osc_margin_grade_traces, the
# grading half of osc_margin_corner. A ladder with missing traces retains its
# available rung measurements and run status. Its bracket is UNDETERMINED and
# stderr lists the corner and trace count.
#
#   sim/oscillator-core/grade_margin_fleet.sh UNITS_PARENT MANIFEST.tsv STAGE OUT_MARGIN.csv OUT_SUMMARY.csv
#
#   UNITS_PARENT  the -o directory of a `klt sim --batch-set` deck run: one
#                 directory per request, each holding <corner-id>/ with the
#                 traces, stdout.bin and unit.json of that ladder
#   MANIFEST.tsv  the manifest gen_decks.py wrote (the declared corners)
#   STAGE         stage1 (nominal rail, no vsup_v column: the layout of
#                 run_pvt_sweep.sh's margin CSVs), stage2 or stage3 (off-nominal
#                 supply corners with vsup_v, in run_supply_stage2.sh's layout)
#
# Both output files must not exist: sim/ evidence is append-only.
set -euo pipefail

EXPERIMENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${SIM_DIR}/.." && pwd)"

[[ $# -eq 5 ]] || { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' >&2; exit 2; }
UNITS="$1" MANIFEST="$2" STAGE="$3" MARGIN_CSV="$4" MARGIN_SUM_CSV="$5"
case "${STAGE}" in stage1|stage2|stage3) ;; *) echo "error: unknown margin stage '${STAGE}'." >&2; exit 2 ;; esac
for f in "${MARGIN_CSV}" "${MARGIN_SUM_CSV}"; do
  [[ -e "${f}" ]] && { echo "error: ${f} already exists; sim/ evidence is append-only." >&2; exit 2; }
done
[[ -f "${MANIFEST}" && -d "${UNITS}" ]] || { echo "error: need MANIFEST.tsv and the units directory." >&2; exit 2; }
# Absolute: the traces are reached through symlinks in the scratch directory, and a relative
# target would dangle there (every rung would read as "did not oscillate").
UNITS="$(cd "${UNITS}" && pwd)"
MANIFEST="$(cd "$(dirname "${MANIFEST}")" && pwd)/$(basename "${MANIFEST}")"

# shellcheck source=../lib.sh
source "${SIM_DIR}/lib.sh"
# shellcheck source=osc_bench.sh
source "${EXPERIMENT_DIR}/osc_bench.sh"

RECORD_ID="${RECORD_ID:-fleet-margin}"
make_scratch_workdir "sg13g2-osc-margin-fleet"

# Absolute paths, so the append-only refusal and the writes name one file.
out_abs() { local d; d="$(cd "$(dirname "$1")" && pwd)"; echo "${d}/$(basename "$1")"; }
mkdir -p "$(dirname "${MARGIN_CSV}")" "$(dirname "${MARGIN_SUM_CSV}")"
MARGIN_CSV="$(out_abs "${MARGIN_CSV}")"
MARGIN_SUM_CSV="$(out_abs "${MARGIN_SUM_CSV}")"
# shellcheck disable=SC2034  # OSC_CSV_RAIL / OSC_VSUP_V / OSC_RTE_OHM are read inside osc_bench.sh
if [[ "${STAGE}" == stage1 ]]; then OSC_CSV_RAIL=0; else OSC_CSV_RAIL=1; fi

# I_tail is V(TE)/R(RTE); RTE is read out of the device section exactly as the
# local bench reads it (osc_derive_body -> osc_body_r_ohm), never hardcoded.
awk '/^\*\*\*\* begin user architecture code/ { exit }
     /^\*\*/ { next } /^[[:space:]]*\.save[[:space:]]/ { next } { print }' \
    "${REPO_ROOT}/design/vco.spice" > "${WORKDIR}/vco_body.spice"
# shellcheck disable=SC2034  # read by osc_margin_grade_traces in osc_bench.sh
OSC_RTE_OHM="$(osc_body_r_ohm "${WORKDIR}/vco_body.spice" RTE)"
# shellcheck disable=SC2034  # osc_write_csv_headers writes a header to every CSV it is given
CSV_OUT="${WORKDIR}/unused-points.csv"
osc_write_csv_headers

total=0 whole=0 missing=() unclean=()
while IFS=$'\t' read -r -u 3 stage corner base mos cap hbt temp rail _varactor ladder prefix; do
  [[ "${stage}" == "${STAGE}" ]] || continue
  total=$((total + 1))
  n_expect=$(( $(wc -w <<<"${ladder}") * 3 ))
  dir="$(find "${UNITS}" -mindepth 2 -maxdepth 2 -type d -name "${corner}" -print -quit)"
  local_rc=1 model_error=1 n_got=0
  if [[ -n "${dir}" && -f "${dir}/unit.json" ]]; then
    # The run classification osc_run_ngspice would have printed, read from the
    # deck's completion record and its engine log (a clean exit is not a
    # verdict: ngspice_model_error is the one pattern).
    if python3 -I -c 'import json,sys; r=json.load(open(sys.argv[1]))["result"]; sys.exit(0 if r["status"]=="pass" and r.get("exit_code")==0 and not r.get("timed_out") else 1)' "${dir}/unit.json"; then
      local_rc=0
    fi
    model_error=1
    if [[ -f "${dir}/stdout.bin" ]]; then
      tr -d '\000' < "${dir}/stdout.bin" > "${WORKDIR}/stdout.log"
      model_error=0
      ngspice_model_error "${WORKDIR}/stdout.log" && model_error=1
    fi
    for rr in ${ladder}; do
      for sig in vdiff vte vtail; do
        if [[ -f "${dir}/${prefix}_${sig}_${rr}" && -s "${dir}/${prefix}_${sig}_${rr}" ]]; then
          ln -s "${dir}/${prefix}_${sig}_${rr}" "${WORKDIR}/${prefix}_${sig}_${rr}"
          [[ -e "${WORKDIR}/${prefix}_${sig}_${rr}" ]] || { echo "error: dangling trace link ${prefix}_${sig}_${rr}" >&2; exit 1; }
          n_got=$((n_got + 1))
        fi
      done
    done
  fi
  traces_complete=0
  if [[ ${n_got} -eq ${n_expect} ]]; then
    traces_complete=1
    whole=$((whole + 1))
  else
    missing+=("${corner}(${n_got}/${n_expect} traces)")
  fi
  [[ "${local_rc}" == 0 && "${model_error}" == 0 ]] || unclean+=("${corner}(rc=${local_rc},model_error=${model_error})")

  # shellcheck disable=SC2034  # read by osc_csv_rail_suffix in osc_bench.sh
  if [[ "${OSC_CSV_RAIL}" == 1 ]]; then OSC_VSUP_V="${rail}"; else OSC_VSUP_V=""; fi
  osc_margin_grade_traces "${base}" "${mos}" "${cap}" "${hbt}" "${temp}" "${ladder}" "${prefix}" "${local_rc}" "${model_error}" "${traces_complete}" || true
  rm -f "${WORKDIR}/${prefix}"_*
done 3< "${MANIFEST}"

echo "row-6 margin ladders, ${STAGE}: $(awk -F, 'NR > 1 { n++; if ($11 == "MET") met++; else if ($11 ~ /STRADDLES/) strad++; else if ($11 == "UNDETERMINED") und++ }
  END { printf "%d/%d corners MET, %d straddling the bound, %d undetermined", met+0, n, strad+0, und+0 }' "${MARGIN_SUM_CSV}")"
echo "declared ${total} ladders; ${whole} returned every declared trace"
if (( ${#missing[@]} )); then echo "INCOMPLETE traces: ${missing[*]}" >&2; fi
if (( ${#unclean[@]} )); then echo "runs not classified clean: ${unclean[*]}" >&2; fi
