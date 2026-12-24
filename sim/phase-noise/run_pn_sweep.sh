#!/usr/bin/env bash
# GRADED row-10/11 phase-noise grid entry point (issue #53): the ISF estimator of
# run_isf_pilot.sh at every point of the 135-point corner set, on the batch fleet.
#
#   run_pn_sweep.sh                      # declare the grid, print the cost; runs nothing
#   run_pn_sweep.sh --list               # the 135 corners, one per line (PDK-free)
#   run_pn_sweep.sh --generate OUTDIR    # write the 135 per-corner requests + grid-plan.csv
#   run_pn_sweep.sh --submit OUTDIR      # submit them (needs PN_SWEEP_ACK_CPU_H >= the estimate)
#   run_pn_sweep.sh --reduce OUTDIR      # reduce the returned units -> OUTDIR/corners.csv
#   run_pn_sweep.sh --grade CORNERS.csv  # grade row 4 from a per-corner status table
#
# WHY ONE REQUEST PER CORNER. The impulse train's timing is baked into the PWL
# sources (a function of the carrier), and the carrier moves 4.1-4.3 GHz across the
# corner set, so each (process, temperature) needs its own deck: the per-corner
# carrier calibration the issue asks for, taken from the oscillator-core fleet grid's
# measured f_osc (Vctrl 1.65 V) rather than from a second pre-run. Where that grid had
# no oscillating unit (every 125 C point), the same process's 27 C carrier is used and
# the corner is marked f0_source=fallback-27C; the reducer measures the true carrier
# and records f0_grid_error_pct, and the grader refuses a corner whose n_plateau < 3.
#
# SPICE NEVER RUNS HERE. --submit goes to the Spot batch fleet (klt sim --batch-set,
# --backend batch, --wait-for-capacity 600). There is deliberately no local path.
#
# --submit SENDS THE PLAN, NOT THE DIRECTORY. klt gets exactly the requests grid-plan.csv
# names -- the files --generate wrote for its (process, temperature) rows, the ones the
# estimate priced -- and a missing one stops the submission before klt is invoked. Anything
# else saved under OUTDIR, such as a backup copy of a corner, is never sent (#550).
#
# THE PLAN IS READ BY HEADER, NEVER BY POSITION. One reader, klt-sim/read_plan.py, names
# every column this entry point and the reduction driver take from grid-plan.csv, so the
# layout is the generator's business alone (#572). A plan without a cost column -- or with
# a cell in it that is not a number -- is refused before klt is invoked: an unreadable cost
# must not become a 0 CPU-h estimate, which the acknowledgement would wave through.
#
# --reduce CLOSES THE LOOP (issue #329). It drives klt-sim/reduce_pn_grid.sh, which reduces
# each returned corner with the SAME estimator functions run_isf_pilot.sh uses -- each with
# its own carrier and impulse spacing out of grid-plan.csv, and its own port-noise points
# out of the grid noise job's per-corner results -- and writes the per-corner table
# --grade reads. A corner that cannot be reduced is listed with a non-pass status and its
# cause; none is dropped and none is given a number. No SPICE runs in --reduce either.
#
# GRADING RULE. Row 4 is graded only when all 135 corners are present, simulated and
# valid; anything else prints INCOMPLETE and grades nothing (grade_pn_grid.py).
#
# COST is derived, not asserted: units x tstop at the pilot's measured 11.19 ps of
# circuit time per wall-clock second (pn_bench.sh), printed before anything starts.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SIM_DIR="$(cd "${HERE}/.." && pwd)"
GEN="${HERE}/klt-sim/gen_isf_request.py"
READ_PLAN="${HERE}/klt-sim/read_plan.py"
UNITS_CSV="${PN_SWEEP_F0_UNITS:-${SIM_DIR}/oscillator-core/records/20261105-152054-a6be03f-pvt-grid-units.csv}"
NPER="${PN_SWEEP_NPER:-9}"   # 9 => plateau 0.35*9.1 = 3.2 periods => n_plateau >= 3 (README)
# PN_SWEEP_VARACTOR=overlay puts the sanctioned varactor card in every generated deck (issue
# #629; the sim/README.md "Model overlay policy" route, gen_isf_request.py --varactor overlay),
# `stock` the matched v0.3.0 control. Unset: the PDK's own subcircuit, as before. The overlay
# needs the pinned PDK library to derive from (PDK_ROOT, sim/env.sh).
GEN_VARACTOR=()
case "${PN_SWEEP_VARACTOR:-}" in
  "") ;;
  overlay | stock) GEN_VARACTOR=(--varactor "${PN_SWEEP_VARACTOR}") ;;
  *) echo "error: PN_SWEEP_VARACTOR='${PN_SWEEP_VARACTOR}' is not 'overlay' or 'stock'; nothing generated" >&2; exit 2 ;;
esac

plan() {  # print the declared grid + derived cost; $1 = dir to generate into
  python3 "${GEN}" --grid "${UNITS_CSV}" "$1" --nper "${NPER}" ${GEN_VARACTOR[@]+"${GEN_VARACTOR[@]}"}
}
# plan_rows <dir> <column>...: grid-plan.csv's rows, each with the named columns in the
# order asked for. Fails with the reader's reason on stderr when a column is missing.
plan_rows() { local dir="$1"; shift; python3 "${READ_PLAN}" "${dir%/}/grid-plan.csv" "$@"; }
# estimate_cpu_h <dir>: the plan's summed cost_cpu_h, rounded as it always was. The reader
# refuses a missing or non-numeric cost column first, so the estimate is never a silent 0.
estimate_cpu_h() {
  local rows
  rows="$(plan_rows "$1" cost_cpu_h --number cost_cpu_h)" || return 2
  local est
  est="$(awk '{ s += $1 } END { printf "%.0f", s }' <<< "${rows}")" || return 2
  # Bash compares integers in 64 bits and wraps: a 20-digit estimate would read as 0 against
  # the acknowledgement. No real plan costs 10^15 CPU-h, so more digits than that is refused.
  [[ "${est}" =~ ^[0-9]{1,15}$ ]] || { echo "error: the plan's cost '${est}' CPU-h is not a plausible estimate" >&2; return 2; }
  printf '%s' "${est}"
}

case "${1:-}" in
  --list)
    python3 "${GEN}" --list ;;
  --generate)
    [[ -n "${2:-}" ]] || { echo "usage: $0 --generate OUTDIR" >&2; exit 2; }
    plan "$2"; EST="$(estimate_cpu_h "$2")"; echo "estimated cost: ${EST} CPU-h (grid-plan.csv)" ;;
  --submit)
    [[ -n "${2:-}" ]] || { echo "usage: $0 --submit OUTDIR  (OUTDIR from --generate)" >&2; exit 2; }
    [[ -f "$2/grid-plan.csv" ]] || { echo "error: $2/grid-plan.csv missing; run --generate first" >&2; exit 2; }
    if ! EST="$(estimate_cpu_h "$2")"; then
      echo "error: $2/grid-plan.csv has no cost to acknowledge; nothing submitted" >&2; exit 2
    fi
    # The batch is what the plan priced: the request the generator wrote for each of its
    # (process, temp_c) rows, at the path it wrote it to -- never a search of OUTDIR, which
    # would send a saved copy of a corner in a backup directory uncounted and unpriced (#550).
    OUTDIR="${2%/}"
    if ! REQUEST_PATHS=$(plan_rows "$2" process temp_c | awk '{ print $1 "_" $2 "C/request-isf-post79.json" }' | sort); then
      echo "error: could not build the request list from $2/grid-plan.csv; nothing submitted" >&2
      exit 2
    fi
    REQS=()
    if [[ -n "$REQUEST_PATHS" ]]; then
      while IFS= read -r r; do REQS+=("${OUTDIR}/$r"); done <<< "$REQUEST_PATHS"
    fi
    echo "about to submit ${#REQS[@]} requests, ~${EST} CPU-h on the shared Spot fleet"
    ACK="${PN_SWEEP_ACK_CPU_H:-0}"
    [[ "${ACK}" =~ ^[0-9]{1,15}$ ]] || ACK=0   # non-ASCII, signed or oversized: no acknowledgement
    ACK=$((10#${ACK}))                          # "08" is a number here, not a bad octal
    [[ "${ACK}" -ge "${EST}" ]] || {
      echo "error: set PN_SWEEP_ACK_CPU_H=${EST} (or more) to acknowledge the cost; nothing submitted" >&2; exit 1; }
    MISSING=()
    for r in "${REQS[@]}"; do [[ -f "$r" ]] || MISSING+=("${r#"${OUTDIR}/"}"); done
    if [[ ${#MISSING[@]} -gt 0 ]]; then
      echo "error: ${#MISSING[@]} of ${#REQS[@]} planned requests not found under $2; nothing submitted" >&2
      printf '  %s\n' "${MISSING[@]}" >&2
      exit 2
    fi
    klt sim --batch-set "${REQS[@]}" --max-in-flight 4 --capacity-retries 5 \
      --wait-for-capacity 600 --submit-only --format json | tee "$2/batch-receipt.json" ;;
  --reduce)
    [[ -n "${2:-}" ]] || { echo "usage: $0 --reduce OUTDIR  (OUTDIR from --generate, with returned evidence)" >&2; exit 2; }
    "${HERE}/klt-sim/reduce_pn_grid.sh" "$2" ;;
  --grade)
    [[ -n "${2:-}" ]] || { echo "usage: $0 --grade CORNERS.csv" >&2; exit 2; }
    python3 "${HERE}/grade_pn_grid.py" "$2" ;;
  "")
    T="$(mktemp -d /tmp/pn-sweep-plan.XXXXXX)"; trap 'rm -rf "${T}"' EXIT
    plan "${T}"
    EST="$(estimate_cpu_h "${T}")"
    echo "grid: 5 MOS x 3 MIM x 3 HBT x 3 T = 135 corners; impulse spacing ${NPER}.1 periods; 6 units/corner"
    echo "estimated cost: ${EST} CPU-h of circuit time (pilot rate 11.19 ps/wall-s, one core)"
    echo "(the issue's ~108 CPU-h was the pre-#79, 3.1-period figure; see README 'graded grid')"
    echo "MEASURED ON THE FLEET (smoke, job klt-sim-1dfa416c0f4a): one 25.18 ns unit ran in 5.73 s wall,"
    echo "  i.e. ~4400 ps/s, ~400x the 11.19 ps/s local-contended constant above -> ~$(awk -v n=810 'BEGIN{printf "%.1f", n*5.73/3600}') CPU-h;"
    echo "  the binding cost is waveform volume (~300 MB/unit, ~240 GB for 810 units), not compute."
    echo "nothing was run. --generate OUTDIR, --submit OUTDIR, --reduce OUTDIR, --grade OUTDIR/corners.csv." ;;
  *) echo "error: unknown argument '$1'" >&2; exit 2 ;;
esac
