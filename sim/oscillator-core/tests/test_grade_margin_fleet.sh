#!/usr/bin/env bash
# PDK-free known-answer check of grade_margin_fleet.sh (issue #50): the row-6
# grading of fleet-run ladders, over synthetic traces in the wrdata form the
# margin deck writes. Runs no simulator: it needs bash, awk and design/vco.spice
# (for RTE), and exercises the real osc_metrics and the real
# osc_margin_grade_traces, the grading half of osc_margin_corner.
#
# Covers: the bracket and its verdicts (MET, STRADDLES BOUND, NOT MET on
# separate corners); I_tail measured from V(TE)/R(RTE) at every rung; the
# stated oscillation criterion deciding each rung; a ladder whose run did not
# classify clean (recorded with its bracket, rc=1); a declared ladder that never
# came back (kept, UNDETERMINED, named on stderr); the stage-1 CSV layout (no
# rail column) and the stage-2 layout (vsup_v); a relative evidence path; the
# append-only refusal.
# Usage: tests/test_grade_margin_fleet.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXPERIMENT_DIR="$(cd "${HERE}/.." && pwd)"
unset PDK_ROOT PDK SG13G2_NGSPICE_MODELS SG13G2_OSDI_DIR OPENVAF_OSDI OSDI_DIR

W="$(mktemp -d)"; trap 'rm -rf "${W}"' EXIT
FAIL=0
check() { if [[ "$2" == "$3" ]]; then echo "PASS $1"; else echo "FAIL $1 (got '$2', want '$3')"; FAIL=1; fi; }

LADDER="20500 41000 61500 82000 123000 164000 246000 328000 492000"   # RREF nominal x the bench's 9 scales
I0="2.0e-04"                                                          # the nominal tail current, A
RTE=2000                                                              # design/vco.spice's RTE, ohms

# make_unit <parent> <unit dir> <status> <exit_code> <n_oscillating_rungs>
# vdiff: a 4 GHz sinusoid of half-amplitude 0.30 V for the first N rungs (peak-to-peak
# 0.598880 V as sampled at 10 ps, far over the 0.100 V criterion) and 0.02 V after it
# (0.039921 V, under it); vte: the DC level of I0 / scale on RTE; vtail: a constant.
make_unit() {
  local d="$1/$2" st="$3" rc="$4" nosc="$5" r k A p="$2"
  mkdir -p "${d}"
  printf '{"result": {"id": "%s", "status": "%s", "exit_code": %s, "timed_out": false}}\n' "$2" "${st}" "${rc}" > "${d}/unit.json"
  printf 'margin_rung 20500\nv(te) = 4.08e-01\n' > "${d}/stdout.bin"
  k=0
  for r in ${LADDER}; do
    k=$((k + 1)); A=0.02; [[ ${k} -le ${nosc} ]] && A=0.30
    awk -v A="${A}" 'BEGIN { for (i = 0; i <= 600; i++) { t = i * 1e-11; printf "%.6e %.6e\n", t, A * sin(2 * 3.141592653589793 * 4e9 * t) } }' > "${d}/${p}_vdiff_${r}"
    awk -v v="$(awk -v i="${I0}" -v s="$(awk -v r="${r}" 'BEGIN { print r / 20500 }')" -v rte="${RTE}" 'BEGIN { printf "%.10g", rte * i / s }')" \
        'BEGIN { for (i = 0; i <= 600; i++) printf "%.6e %.10g\n", i * 1e-11, v }' > "${d}/${p}_vte_${r}"
    awk 'BEGIN { for (i = 0; i <= 600; i++) printf "%.6e 2.5\n", i * 1e-11 }' > "${d}/${p}_vtail_${r}"
  done
}
# rungs x1..x4 oscillate -> bracket [4, 6]: MET
make_unit "${W}/ev/req-1" mg_vco_tt_cap_typ_hbt_typ_27c pass 0 4
# rungs x1..x2 only -> bracket [2, 3]: the upper end IS the bound: STRADDLES BOUND
make_unit "${W}/ev/req-1" mg_vco_ss_cap_wcs_hbt_wcs_125c pass 0 2
# the bracket is MET ([16, 24]) but the run exited non-zero: recorded with rc=1
make_unit "${W}/ev/req-1" mg_vco_ss_cap_bcs_hbt_bcs_125c error 1 8
# rung x1 only -> bracket [1, 2]: NOT MET
make_unit "${W}/ev/req-1" mg_vco_fs_cap_wcs_hbt_bcs_125c pass 0 1
make_unit "${W}/ev/req-2" mg_s2_SLOW_2.970v_-40c pass 0 6
{
  printf 'stage\tcorner\tbase\tmos\tcap\thbt\ttemp_c\trail_v\tvaractor\tladder_ohm\tprefix\n'
  printf 'stage1\tmg_vco_tt_cap_typ_hbt_typ_27c\tvco_tt_cap_typ_hbt_typ_27c\ttt\tcap_typ\thbt_typ\t27\t3.3\tpdk\t%s\tmg_vco_tt_cap_typ_hbt_typ_27c\n' "${LADDER}"
  printf 'stage1\tmg_vco_ss_cap_wcs_hbt_wcs_125c\tvco_ss_cap_wcs_hbt_wcs_125c\tss\tcap_wcs\thbt_wcs\t125\t3.3\trd125\t%s\tmg_vco_ss_cap_wcs_hbt_wcs_125c\n' "${LADDER}"
  printf 'stage1\tmg_vco_ss_cap_bcs_hbt_bcs_125c\tvco_ss_cap_bcs_hbt_bcs_125c\tss\tcap_bcs\thbt_bcs\t125\t3.3\trd125\t%s\tmg_vco_ss_cap_bcs_hbt_bcs_125c\n' "${LADDER}"
  printf 'stage1\tmg_vco_fs_cap_wcs_hbt_bcs_125c\tvco_fs_cap_wcs_hbt_bcs_125c\tfs\tcap_wcs\thbt_bcs\t125\t3.3\trd125\t%s\tmg_vco_fs_cap_wcs_hbt_bcs_125c\n' "${LADDER}"
  # declared, never came back (no directory at all)
  printf 'stage1\tmg_vco_ff_cap_bcs_hbt_bcs_-40c\tvco_ff_cap_bcs_hbt_bcs_-40c\tff\tcap_bcs\thbt_bcs\t-40\t3.3\tpdk\t%s\tmg_vco_ff_cap_bcs_hbt_bcs_-40c\n' "${LADDER}"
  printf 'stage2\tmg_s2_SLOW_2.970v_-40c\ts2_SLOW_2.970v_-40c\tss\tcap_wcs\thbt_wcs\t-40\t2.970\tpdk\t%s\tmg_s2_SLOW_2.970v_-40c\n' "${LADDER}"
} > "${W}/manifest.tsv"

"${EXPERIMENT_DIR}/grade_margin_fleet.sh" "${W}/ev" "${W}/manifest.tsv" stage1 "${W}/m.csv" "${W}/ms.csv" > "${W}/out.txt" 2> "${W}/out.err"
check "stage 1 exit 0" "$?" "0"
check "stage-1 margin header (no rail column)" "$(head -1 "${W}/m.csv")" "corner,mos,cap,hbt,temp_c,rung,rref_ohm,itail_a,v_te_mean_v,v_tail_mean_v,vpp_diff_late_v,f_late_hz,osc_criterion_v,oscillates"
check "nine rungs per declared ladder" "$(tail -n +2 "${W}/m.csv" | wc -l | tr -d ' ')" "45"
check "oscillates follows the criterion" "$(awk -F, -v c=vco_tt_cap_typ_hbt_typ_27c 'NR > 1 && $1 == c { o = o $NF } END { print o }' "${W}/m.csv")" "yesyesyesyesnonononono"
# every rung's I_tail equals the nominal current over that rung's RREF scale (the
# synthetic V(TE) carries ten digits, so the comparison is to five)
check "I_tail is V(TE)/R(RTE) at every rung" "$(awk -F, -v c=vco_tt_cap_typ_hbt_typ_27c -v i0="${I0}" 'NR > 1 && $1 == c { s = $7 / 20500; e = ($8 - i0 / s) / (i0 / s); if (e < 0) e = -e; if (e > 1e-5) bad++ } END { print (bad + 0 == 0) ? "within 1e-5 at all 9 rungs" : "bad " bad + 0 }' "${W}/m.csv")" "within 1e-5 at all 9 rungs"
check "late swing under the criterion reads no" "$(awk -F, -v c=vco_tt_cap_typ_hbt_typ_27c 'NR > 1 && $1 == c && $6 == 5 { print $11, $NF }' "${W}/m.csv")" "3.992106e-02 no"
check "late swing over it reads yes" "$(awk -F, -v c=vco_tt_cap_typ_hbt_typ_27c 'NR > 1 && $1 == c && $6 == 4 { print $10, $11, $12, $NF }' "${W}/m.csv")" "2.500000e+00 5.988160e-01 4.000000e+09 yes"
check "summary header" "$(head -1 "${W}/ms.csv")" "corner,mos,cap,hbt,temp_c,itail_nominal_a,itail_last_osc_a,itail_first_fail_a,margin_lower_bound,margin_upper_bound,row6_verdict,row6_bound,ngspice_rc,model_error"
line() { awk -F, -v c="$1" 'NR > 1 && $1 == c' "${W}/ms.csv"; }
check "bracket [4, 6] MET" "$(line vco_tt_cap_typ_hbt_typ_27c | cut -d, -f6-15)" "2.000000e-04,5.000000e-05,3.333333e-05,4,6,MET,3.0,rc=0,model_error=0"
check "bracket [2, 3] straddles" "$(line vco_ss_cap_wcs_hbt_wcs_125c | cut -d, -f9-15)" "2,3,STRADDLES BOUND,3.0,rc=0,model_error=0"
check "bracket [1, 2] NOT MET" "$(line vco_fs_cap_wcs_hbt_bcs_125c | cut -d, -f9-11)" "1,2,NOT MET"
check "unclean run keeps its bracket and rc" "$(line vco_ss_cap_bcs_hbt_bcs_125c | cut -d, -f9-15)" "16,24,MET,3.0,rc=1,model_error=0"
check "missing ladder is kept as undetermined" "$(line vco_ff_cap_bcs_hbt_bcs_-40c | cut -d, -f6-15)" "nan,nan,nan,nan,nan,UNDETERMINED,3.0,rc=1,model_error=1"
check "all nine missing rungs have unknown oscillation status" "$(awk -F, '$1 == "vco_ff_cap_bcs_hbt_bcs_-40c" && $NF == "unknown" { n++ } END { print n + 0 }' "${W}/m.csv")" "9"
check "the stage-2 ladder is not in the stage-1 file" "$(grep -c s2_SLOW "${W}/ms.csv")" "0"
check "one bracket printed per ladder" "$(grep -c '^\[mg_.*\] margin_proxy ' "${W}/out.txt")" "5"
check "summary line" "$(grep '^row-6 margin ladders, stage1:' "${W}/out.txt")" "row-6 margin ladders, stage1: 2/5 corners MET, 1 straddling the bound, 1 undetermined"
check "trace count line" "$(grep '^declared ' "${W}/out.txt")" "declared 5 ladders; 4 returned every declared trace"
check "incomplete traces named" "$(grep -c 'INCOMPLETE traces: mg_vco_ff_cap_bcs_hbt_bcs_-40c(0/27 traces)' "${W}/out.err")" "1"
check "unclean runs named" "$(grep -c 'runs not classified clean: mg_vco_ss_cap_bcs_hbt_bcs_125c(rc=1,model_error=0) mg_vco_ff_cap_bcs_hbt_bcs_-40c(rc=1,model_error=1)' "${W}/out.err")" "1"

"${EXPERIMENT_DIR}/grade_margin_fleet.sh" "${W}/ev" "${W}/manifest.tsv" stage2 "${W}/m3.csv" "${W}/ms3.csv" > "${W}/out3.txt" 2> "${W}/out3.err"
check "stage 2 exit 0" "$?" "0"
check "stage-2 margin header carries vsup_v" "$(head -1 "${W}/m3.csv")" "corner,mos,cap,hbt,temp_c,rung,rref_ohm,itail_a,v_te_mean_v,v_tail_mean_v,vpp_diff_late_v,f_late_hz,osc_criterion_v,oscillates,vsup_v"
check "stage-2 ladder only, with its rail" "$(tail -1 "${W}/ms3.csv" | cut -d, -f1,9-11,15)" "s2_SLOW_2.970v_-40c,8,12,MET,2.970"
# Grade the same fixture traces under the stage-3 manifest selector. Both
# off-nominal stages must keep the rail and use the same bracket.
sed 's/^stage2/stage3/' "${W}/manifest.tsv" > "${W}/stage3.tsv"
"${EXPERIMENT_DIR}/grade_margin_fleet.sh" "${W}/ev" "${W}/stage3.tsv" stage3 "${W}/s3.csv" "${W}/s3-summary.csv" > /dev/null
check "stage 3 exit 0" "$?" "0"
check "stage 3 preserves the rail and bracket" "$(cmp -s "${W}/ms3.csv" "${W}/s3-summary.csv" && echo same)" "same"
check "append-only refusal" "$("${EXPERIMENT_DIR}/grade_margin_fleet.sh" "${W}/ev" "${W}/manifest.tsv" stage1 "${W}/m.csv" "${W}/ms.csv" 2>&1 | grep -c 'already exists; sim/ evidence is append-only')" "1"
# A relative evidence path must be resolved: reached through symlinks in a scratch directory, a
# relative target would dangle there and every rung would read as "did not oscillate".
(cd "${W}" && "${EXPERIMENT_DIR}/grade_margin_fleet.sh" ev manifest.tsv stage2 "${W}/m4.csv" "${W}/ms4.csv" > /dev/null 2>&1)
check "a relative units path grades identically" "$(cmp -s "${W}/ms3.csv" "${W}/ms4.csv" && cmp -s "${W}/m3.csv" "${W}/m4.csv" && echo same)" "same"

partial=mg_vco_ss_cap_wcs_hbt_wcs_125c
rm "${W}/ev/req-1/${partial}/${partial}_vdiff_41000"
"${EXPERIMENT_DIR}/grade_margin_fleet.sh" "${W}/ev" "${W}/manifest.tsv" stage1 "${W}/partial.csv" "${W}/partial-summary.csv" > /dev/null 2> "${W}/partial.err"
check "partial ladder grading exits 0" "$?" "0"
check "partial ladder is named" "$(grep -F -c "${partial}(26/27 traces)" "${W}/partial.err")" "1"
check "partial ladder bracket is undetermined after a clean run" "$(awk -F, '$1 == "vco_ss_cap_wcs_hbt_wcs_125c" { print $9,$10,$11,$13,$14 }' "${W}/partial-summary.csv")" "nan nan UNDETERMINED rc=0 model_error=0"
check "missing differential trace keeps the current but leaves oscillation unknown" "$(awk -F, '$1 == "vco_ss_cap_wcs_hbt_wcs_125c" && $7 == 41000 { print $8,$11,$12,$14 }' "${W}/partial.csv")" "1.000000e-04 nan nan unknown"
exit "${FAIL}"
