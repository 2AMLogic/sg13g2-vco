#!/usr/bin/env bash
# Reduce the fleet-run ISF pilot inputs (issue #94) with the SAME estimator functions
# run_isf_pilot.sh uses (sim/lib.sh pn_* and sim/oscillator-core/osc_bench.sh), so the only
# thing that changed versus the pre-#79 pilot is where the SPICE ran, not how it is read.
#
#   reduce_isf_fleet.sh [options] <traces-dir (index.tsv + .dat)> <noise-tank in> <noise-tail in> <record-id> [f0_nom]
#
# Writes <outdir>/<id>-pilot-{isf,realizations,portnoise,summary}.csv (<outdir> defaults to
# sim/phase-noise/records). Exits non-zero, publishing nothing, on any invalid trace /
# incomplete ensemble / unresolvable port-noise value, exactly as run_isf_pilot.sh does
# (issue #137, #157).
#
# ONE CORNER PER INVOCATION. Everything that identifies the corner is an option, so the
# 135-corner grid driver (klt-sim/reduce_pn_grid.sh, issue #329) can drive this file 135
# times without every summary claiming to be tt_typ_typ at 27 C -- which is what the
# hardcoded preamble used to say, and what the grader would have seen as one corner
# repeated 135 times. The four positionals and the optional fifth keep their pre-#329
# meaning, so the invocation cited in record 20261105-200000-6834172 still runs and still
# produces that record's numbers byte for byte.
#
#   --process <mos_cap_hbt>  corner process bundle for the summary preamble (default tt_typ_typ)
#   --temp <C>               corner temperature for the summary preamble (default 27)
#   --nper <N>               integer part of the impulse spacing in carrier periods. MUST equal
#                            the --nper the deck was GENERATED at (gen_isf_request.py): the
#                            impulse instants are baked into the PWL sources, and this is what
#                            rebuilds the schedule they are read against. Default PN_IMP_NPER
#                            (3, the pilot's); the graded grid generates at 9.
#   --outdir <dir>           where the four CSVs go (default sim/phase-noise/records). The
#                            append-only refusal applies to the records dir only -- a run's own
#                            OUTDIR is scratch, so re-reducing a corner there overwrites.
#   --f0 <Hz>                same as the fifth positional (the grid-design carrier).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/.." && pwd)"; SIM_DIR="$(cd "${EXPERIMENT_DIR}/.." && pwd)"
# shellcheck source=../../lib.sh
source "${SIM_DIR}/lib.sh"
# shellcheck source=../../oscillator-core/osc_bench.sh
source "${SIM_DIR}/oscillator-core/osc_bench.sh"
# shellcheck source=../pn_bench.sh
source "${EXPERIMENT_DIR}/pn_bench.sh"

usage() { sed -n '6,30p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

ARG_PROCESS="tt_typ_typ"; ARG_TEMP="27"; ARG_NPER="${PN_IMP_NPER}"; ARG_OUTDIR=""; ARG_F0=""
NPOS=0; P1=""; P2=""; P3=""; P4=""; P5=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --process) ARG_PROCESS="${2:?--process needs a value}"; shift 2 ;;
    --temp)    ARG_TEMP="${2:?--temp needs a value}"; shift 2 ;;
    --nper)    ARG_NPER="${2:?--nper needs a value}"; shift 2 ;;
    --outdir)  ARG_OUTDIR="${2:?--outdir needs a value}"; shift 2 ;;
    --f0)      ARG_F0="${2:?--f0 needs a value}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    --*)       echo "error: unknown option '$1'" >&2; usage >&2; exit 2 ;;
    *) NPOS=$((NPOS + 1))
       case "${NPOS}" in
         1) P1="$1" ;; 2) P2="$1" ;; 3) P3="$1" ;; 4) P4="$1" ;; 5) P5="$1" ;;
         *) echo "error: too many positional arguments (got '$1')" >&2; exit 2 ;;
       esac; shift ;;
  esac
done
[[ "${NPOS}" -ge 4 ]] || { echo "error: need 4 positional arguments" >&2; usage >&2; exit 2; }
TR="${P1}"; NTANK="${P2}"; NTAIL="${P3}"; ID="${P4}"
# grid-design carrier (must equal the --f0 given to gen_isf_request.py); default = pn_bench.sh value
PN_F0_NOM="${ARG_F0:-${P5:-${PN_F0_NOM}}}"
PN_IMP_NPER="${ARG_NPER}"

# Corner identity. The summary preamble used to hardcode tt / cap_typ / hbt_typ / 27 C;
# it is now this corner's own, because the grader keys its rows on (process, temp_c).
case "${ARG_PROCESS}" in
  *_*_*) MOS_SEC="${ARG_PROCESS%%_*}"
         CAP_SEC="${ARG_PROCESS#*_}"; CAP_SEC="${CAP_SEC%%_*}"
         HBT_SEC="${ARG_PROCESS##*_}" ;;
  *) echo "error: --process '${ARG_PROCESS}' is not <mos>_<cap>_<hbt>" >&2; exit 2 ;;
esac

RECORDS_DIR="${EXPERIMENT_DIR}/records"
OUT_DIR="${ARG_OUTDIR:-${RECORDS_DIR}}"
mkdir -p "${OUT_DIR}"
OUT_DIR="$(cd "${OUT_DIR}" && pwd)"
OUT="${OUT_DIR}/${ID}"
# shellcheck disable=SC2034  # read by pn_write_csv_headers / pn_reduce_realization (pn_bench.sh)
ISF_CSV="${OUT}-pilot-isf.csv"; REAL_CSV="${OUT}-pilot-realizations.csv"
NOISE_CSV="${OUT}-pilot-portnoise.csv"; SUMMARY_CSV="${OUT}-pilot-summary.csv"
# Append-only applies to the committed evidence dir, never to a run's scratch OUTDIR --
# re-reducing one corner of a grid must not be a hard abort (issue #329).
if [[ "${OUT_DIR}" == "${RECORDS_DIR}" ]]; then
  [[ ! -e "${SUMMARY_CSV}" ]] || { echo "error: ${SUMMARY_CSV} exists (records are append-only)" >&2; exit 1; }
fi
W="$(mktemp -d)"; trap 'rm -rf "${W}"' EXIT

pn_init_schedule
pn_write_csv_headers

# ---- port noise: the PN_NOISE_NPTS inoise_spectrum points the fleet returned
# The k-th frequency of the declared linear sweep, derived from the band constants rather
# than re-hardcoded as "3+k GHz" (it has to agree with the deck gen_isf_request.py wrote).
freq_k() {
  awk -v a="${PN_NOISE_FSTART}" -v b="${PN_NOISE_FSTOP}" -v n="${PN_NOISE_NPTS}" -v k="$1" \
    'BEGIN { printf "%.6e", (n > 1) ? a + (b - a) * k / (n - 1) : a }'
}
# noise_points <file> -> one "<freq_hz> <inoise>" line per declared point.
noise_points() {
  local f="$1" t k v
  [[ -f "${f}" ]] || { echo "error: port-noise input ${f} does not exist" >&2; return 1; }
  # (a) an ngspice `print inoise_spectrum` table -- the local bench's own output, read with
  #     the lib's existing parser rather than a second one.
  t="$(pn_inoise_table "${f}")"
  if [[ -n "${t}" ]]; then printf '%s\n' "${t}"; return 0; fi
  # (b) a bare "<freq> <inoise>" table: THIS corner's own points, as extract_inoise.py pulls
  #     them per corner out of a multi-corner job's report.json.
  if awk 'NF == 0 { next } NF != 2 { bad = 1 } { n++ } END { exit (bad || n == 0) ? 1 : 0 }' "${f}"; then
    awk 'NF == 2 { print $1, $2 }' "${f}"; return 0
  fi
  # (c) a klt-sim submit.stdout. Its "worst=" is a per-measurement extremum ACROSS the job's
  #     corners, so this path is correct ONLY for a single-corner job -- which is what the
  #     pre-#329 pilot submitted, and why it is kept. The 135-corner grid puts every corner
  #     in ONE noise job per port, so it must come in through (a) or (b) instead (issue #329).
  for k in $(seq 0 $((PN_NOISE_NPTS - 1))); do
    v="$(sed -n "s/^ *inoise_${k} \[pass\] *worst=\([^ ]*\).*/\1/p" "${f}")"
    [[ -n "${v}" ]] || { echo "error: no inoise_${k} in ${f}" >&2; return 1; }
    echo "$(freq_k "${k}") ${v}"
  done
}
for port in tank tail; do
  f="${NTANK}"; [[ "${port}" == "tail" ]] && f="${NTAIL}"
  PTS="$(noise_points "${f}")" || { echo "error: ${port}-port noise unresolved from ${f}" >&2; exit 1; }
  NPTS_GOT="$(printf '%s\n' "${PTS}" | grep -c '[^[:space:]]' || true)"
  [[ "${NPTS_GOT}" -eq "${PN_NOISE_NPTS}" ]] || {
    echo "error: ${port}-port noise: ${NPTS_GOT} point(s) in ${f}, need ${PN_NOISE_NPTS}" >&2; exit 1; }
  printf '%s\n' "${PTS}" | awk -v p="${port}" 'NF == 2 { print p "," $1 "," $2 }' >> "${NOISE_CSV}"
done
# noise_median <port>: the shared reducer (sim/lib.sh pn_inoise_median, the ONE
# port-noise median the local pilot reads S_i through too -- issue #652) over
# this port's current column of the published NOISE_CSV. As before, only the
# current is judged here.
noise_median() {
  awk -F, -v p="$1" 'NR > 1 && $1 == p { print $3 }' "${NOISE_CSV}" | pn_inoise_median
}
SI_TANK_SQRT="$(noise_median tank)"; SI_TAIL_SQRT="$(noise_median tail)"
# A non-finite median is the "missing port-noise value" failure mode: it would otherwise
# reach pn_l_dbc and come back as a nan L, i.e. a corner with no number and no cause.
for q in "tank ${SI_TANK_SQRT}" "tail ${SI_TAIL_SQRT}"; do
  set -- ${q}
  pn_is_finite "$2" || { echo "error: $1-port noise median is '$2' (a malformed, non-finite or non-positive point in the ${PN_NOISE_NPTS}-point band); no summary published" >&2; exit 1; }
done
# shellcheck disable=SC2034  # read by pn_reduce_realization (pn_bench.sh)
SI_TANK="$(awk -v s="${SI_TANK_SQRT}" 'BEGIN{ printf "%.8e", s*s }')"
# shellcheck disable=SC2034  # read by pn_reduce_realization (pn_bench.sh)
SI_TAIL="$(awk -v s="${SI_TAIL_SQRT}" 'BEGIN{ printf "%.8e", s*s }')"
# shellcheck disable=SC2034  # read by pn_summary_rows_common (pn_bench.sh)
NOISE_FLAT_TANK="$(pn_noise_band_spread tank "${NOISE_CSV}")"
# shellcheck disable=SC2034  # read by pn_summary_rows_common (pn_bench.sh)
NOISE_FLAT_TAIL="$(pn_noise_band_spread tail "${NOISE_CSV}")"
echo "[pnoise] tank median ${SI_TANK_SQRT} A/sqrt(Hz), tail ${SI_TAIL_SQRT}"

dat() { echo "${TR}/dqd_${1}_dqt_${2}.dat"; }
REF="$(dat 0 0)"
pn_require_valid_trace ref "${REF}" "${PN_TMEAS_START}" "${PN_TSTOP_S}"
THR="$(pn_window_mean "${REF}" "${PN_TMEAS_START}" "${PN_TSTOP_S}")"
pn_crossings "${REF}" "${PN_TMEAS_START}" "${PN_TSTOP_S}" "${THR}" > "${W}/ref.cross"
read -r F0_MEAS VPP_MEAS CYCLES_MEAS _a _b _c _d _e <<<"$(osc_metrics "${REF}" "${PN_TMEAS_START}" "${PN_TSTOP_S}")"
echo "[ref] f_osc = ${F0_MEAS} Hz, Vpp_diff = ${VPP_MEAS} V, ${CYCLES_MEAS} cycles"
# osc_metrics reports f_osc = 0 for "fewer than 3 crossings in the window", i.e. a valid
# trace that did not oscillate (sim/README.md rule 4). Say so here rather than letting it
# surface as an unexplained empty ensemble several hundred lines later.
awk -v f="${F0_MEAS}" "${PN_AWK_FINITE}"'BEGIN{ exit (pn_fin(f) && f+0 > 0) ? 0 : 1 }' || {
  echo "error: reference trace ${REF} did not oscillate over ${PN_TMEAS_START}..${PN_TSTOP_S} s (f_osc = ${F0_MEAS} Hz); no summary published" >&2; exit 1; }
F0_GRID_ERR_PCT="$(awk -v a="${F0_MEAS}" -v b="${PN_F0_NOM}" 'BEGIN{ printf "%.4f", 100*(a/b - 1) }')"

idx=0; for dq in ${PN_TANK_DQ_LIST}; do idx=$((idx+1)); pn_reduce_realization tank "${idx}" "${dq}" "$(dat "${dq}" 0)" "${W}"; done
idx=0; for dq in ${PN_TAIL_DQ_LIST}; do idx=$((idx+1)); pn_reduce_realization tail "${idx}" "${dq}" "$(dat 0 "${dq}")" "${W}"; done

if ! pn_reduce_ports "${REAL_CSV}"; then
  echo "error: ensemble incomplete or non-finite; no summary published" >&2; exit 1; fi
{
  pn_summary_rows_common head "${MOS_SEC}" "cap_${CAP_SEC}" "hbt_${HBT_SEC}" "${ARG_TEMP}" "3.3" "supply rail simulated"
  echo "imp_nper,${PN_IMP_NPER},periods,integer part of the impulse spacing the deck was generated at"
  echo "f0_nominal,${PN_F0_NOM},Hz,the carrier the impulse spacing was designed around (grid-design parameter)"
  pn_summary_rows_common mid
  echo "f0_grid_error_pct,${F0_GRID_ERR_PCT},%,measured carrier vs the nominal the impulse spacing was designed around"
  pn_summary_rows_common tail
} >> "${SUMMARY_CSV}"
echo "wrote ${SUMMARY_CSV}"
echo "verdict 1 MHz (row-4 orientation only): $(pn_verdict "${L1_MEAN}" "${PN_ROW4_1M_TARGET}" "${PN_ROW4_1M_STRETCH}")"
echo "verdict 10 MHz (row-4 orientation only): $(pn_verdict "${L10_MEAN}" "${PN_ROW4_10M_TARGET}" "${PN_ROW4_10M_STRETCH}")"
