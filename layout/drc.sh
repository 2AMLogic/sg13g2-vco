#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# drc.sh -- re-run the design-rule and guard-ring evidence for layout/vco.gds
# and rewrite the committed reports under layout/drc/.
#
#   layout/drc.sh
#
# No arguments, no GUI, no PDK overlay (none of these checks instantiates a
# PCell -- they all read the committed stream).  It is the DRC counterpart of
# layout/generate.sh: generate.sh produces the layout, this produces the
# evidence about it.  Exit status is 0 when every check lands on the verdict
# recorded in layout/PROVENANCE.md sections 12-13, non-zero on any drift -- so a
# PDK, PCell or deck change that moves a verdict fails here rather than
# silently rewriting the record.
#
# WHAT IT WRITES (all committed, all repo-root-relative inside, no host paths):
#   layout/drc/vco-drc.json         `klt drc --deck sg13g2` (curated deck) --
#                                   kept as a diagnostic: its 64 x
#                                   nwell.enclosing.pactiv.1 hits are a
#                                   deck artefact -- section 12's missing
#                                   carve-out, issue #315 (the 0.6.0
#                                   deck's 8 Cnt.c hits are history only:
#                                   the pinned 0.8.0 deck reports zero
#                                   of them)
#   layout/drc/vco-drc-ihp.json     IHP's own primary runset (tech/drc/
#                                   ihp-sg13g2.drc) via `klt drc --engine
#                                   klayout --expect-rule-categories N` --
#                                   the DRC report of record (status clean)
#   layout/drc/vco-drc-ihp-assertion.json  how N was derived (static deck
#                                   review, not the run), the tool/engine
#                                   revisions, the exact invocation, the
#                                   negative controls and the scope limits
#   layout/drc/vco-ring-check.json  guard-ring annulus evidence + its negative
#                                   control
#   layout/drc/vco-cnt-c-control.json  the same deck re-run against a
#                                   DIAGNOSTIC copy of the stream carrying
#                                   the one `Cnt.c` term klt's deck drops:
#                                   joining it does not clear the surviving
#                                   64 nwell.enclosing.pactiv.1 hits, so
#                                   they are NOT a Cnt.c artefact (the
#                                   0.6.0 deck's 8 x activ.enclosing.cont.1
#                                   is the historical case it was first
#                                   built for)
#
# READ layout/PROVENANCE.md sections 12 and 13 BEFORE CITING ANY OF THIS.
# The curated-engine report (vco-drc.json) is NOT `status: clean`, and the
# reason is a deck defect rather than a layout defect (section 12); it is
# kept as a diagnostic.  The IHP-native report is `status: clean` with known
# coverage ONLY because the run vouches, via --expect-rule-categories, for a
# rule-category count derived independently from the deck source
# (layout/scripts/ihp_deck_categories.py) -- a caller's documented claim
# about this deck and invocation, not proof that every process rule in the
# DRM ran.  Chip-level density/fill, antenna and the `maximal` runset are
# outside the deck that ran (section 13).
#
# TOOLS.  The curated deck, ring-check and Cnt.c control use `klt` on PATH
# (tagged 0.8.0, the version the committed reports reproduce under; the
# claims pin, .github/klt-version, moved to 0.9.2 in #416, and these records
# regenerate under it via #266) and `klayout` on PATH for the helper
# scripts.  The IHP-native run needs klayout-tools at the PR #2803 merge
# revision and KLayout 0.30.12; layout/scripts/native_drc_env.sh provisions
# both, pinned, into the gitignored scratch area (NATIVE_DRC_ENV, default
# layout/build/native-drc-env) -- see that script.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${HERE}/.." && pwd)"
OUT="${HERE}/drc"
SCRATCH="${DRC_SCRATCH_DIR:-${HERE}/build/drc}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: $1 not on PATH" >&2; exit 1; }; }
need klt
need klayout
need python3

mkdir -p "${OUT}" "${SCRATCH}"
cd "${REPO_ROOT}"   # every path recorded in a report is repo-root-relative

GDS="layout/vco.gds"
# The guard ring's Activ outer box (floorplan.py RING), as the clip window
# that isolates it from the rest of the block on these shared layers.
RING_REGION='[-80.0,-106.0,105.0,-16.0]'
# ptap1 draws the ring on Activ (1/0), pSD (14/0) and Metal1 (8/0).
RING_LAYERS="1,0 14,0 8,0"

# KLayout emits a `psutil` warning per library load that is pure noise.
# Same noise filter as generate.sh: the psutil warning and the headless-host
# tkinter notice are both pure noise for these read-back helpers.
filt() { grep -v -e "^Warning: Python package 'psutil' not found!$" \
                 -e "^Could not import tkinter. No callback support.$" \
                 -e "^Warning: No tkinter installed. No callback support.*$" \
                 || true; }
KLSCRATCH="${SCRATCH}/klayout-scratch"
mkdir -p "${KLSCRATCH}"

echo "== tools: $(klt --version 2>&1 | head -1) / $(klayout -v 2>&1 | head -1)"
# The curated deck's hash and `released: true` (section 12) are the TAGGED
# 0.8.0 wheel's -- the one .github/workflows/signoff.yml pinned when these
# reports were recorded (the claims pin moved to 0.9.2 in #416; see the TOOLS
# note above).  A post-tag
# git build reports "0.8.1.devN+g<sha>" but ships a different curated deck,
# so it would silently rewrite the diagnostic reports with another deck.
[[ "$(klt --version 2>&1 | head -1)" == "klt 0.8.0" ]] || {
  echo "error: \`klt\` on PATH is '$(klt --version 2>&1 | head -1)', not the" \
       "tagged release 'klt 0.8.0' the curated reports are recorded with." \
       "Put a throwaway venv first on PATH, e.g." \
       "uv venv layout/build/klt-0.8.0 && VIRTUAL_ENV=layout/build/klt-0.8.0" \
       "uv pip install klayout-tools==0.8.0 (README, 'DRC')." >&2; exit 1; }

# ------------------------------------------------------------------- drc --
# `klt drc` exits 3 on `status: violations`; that is a verdict, not a crash,
# so the exit status is captured rather than allowed to kill the script.
echo "== drc: klt drc --deck sg13g2 --top vco"
rc=0
klt drc "${GDS}" --deck sg13g2 --top vco --format json \
  > "${OUT}/vco-drc.json" || rc=$?
[[ "${rc}" -eq 0 || "${rc}" -eq 3 ]] || {
  echo "error: klt drc failed (exit ${rc}), not a violations verdict" >&2
  cat "${OUT}/vco-drc.json" >&2; exit 1; }

# ------------------------------------------------------------- ring-check --
# A `continuous` verdict is only evidence if the SAME invocation reports
# `broken` on a layout whose ring is actually open, so every layer set is run
# twice: once on the committed stream and once on a copy with one of the four
# ptap1 bars deleted.  A layer whose negative control also comes back
# `continuous` is NOT discriminating -- the ring shares that layer with
# unrelated geometry inside the clip window -- and is recorded as such instead
# of being counted as evidence.
echo "== ring-check: guard-ring annulus, with a negative control per layer"
BROKEN="${SCRATCH}/vco_broken_ring.gds"
KLAYOUT_PATH="${KLSCRATCH}" klayout -zz -r "${HERE}/scripts/break_ring.py" \
  -rd gds="${GDS}" -rd out="${BROKEN}" -rd cell=ptap1 2>&1 | filt

for ld in ${RING_LAYERS}; do
  l="${ld%,*}"; d="${ld#*,}"
  for which in intact broken; do
    in="${GDS}"; [[ "${which}" == broken ]] && in="${BROKEN}"
    klt ring-check "${in}" --layers "[[${l},${d}]]" --region "${RING_REGION}" \
      --top vco --ignore-enclosed --format json \
      > "${SCRATCH}/ring-${l}-${d}-${which}.json" || true
  done
done

# shellcheck disable=SC2086  # RING_LAYERS is a deliberate argv list, one per layer
python3 -I "${HERE}/scripts/drc_record.py" ring-check \
    "${OUT}/vco-ring-check.json" "${SCRATCH}" "${GDS}" "${RING_REGION}" ${RING_LAYERS}

# ----------------------------------------------------------- Cnt.c control --
# Are the remaining violations the layout's or the deck's?  Answered with
# klt's OWN check rather than a re-implementation of it: the same deck, same
# engine and same layout are re-run against a diagnostic copy that carries the
# single rule term klt's curated `Cnt.c` drops (`.join(activ_mask)`).  See
# layout/scripts/activ_mask_overlay.py -- that copy is an experiment, not a
# layout, and is written to scratch, never committed.
echo "== cnt-c-control: supply the one dropped Cnt.c term and re-run the deck"
OVERLAY="${SCRATCH}/vco_activ_mask_overlay.gds"
KLAYOUT_PATH="${KLSCRATCH}" klayout -zz -r "${HERE}/scripts/activ_mask_overlay.py" \
  -rd gds="${GDS}" -rd out="${OVERLAY}" 2>&1 | filt
rc=0
klt drc "${OVERLAY}" --deck sg13g2 --top vco --format json \
  > "${SCRATCH}/overlay-drc.json" || rc=$?
[[ "${rc}" -eq 0 || "${rc}" -eq 3 ]] || {
  echo "error: klt drc on the control stream failed (exit ${rc})" >&2; exit 1; }

python3 -I "${HERE}/scripts/drc_record.py" cnt-c-control \
    "${OUT}/vco-cnt-c-control.json" "${OUT}/vco-drc.json" \
    "${SCRATCH}/overlay-drc.json" "${GDS}"

# ------------------------------------------------- IHP-native deck of record --
# IHP's own primary DRC runset, run through klt's klayout engine against the
# same committed stream.  This is the deck that implements the process rules
# the curated deck approximates -- including Cnt.c as IHP wrote it, NBL.b,
# the 5 nm grid (rule 3.1) and the 0/45/90 edge-angle rules (3.2) -- so it
# is the strongest available statement about the layout itself, and its
# report is the DRC report of record (PROVENANCE.md section 13).
#
# Its `clean` label rests on klt's opt-in coverage assertion
# (`--expect-rule-categories N`, klayout-tools PR #2803): without it klt
# caps every zero-finding external-deck run at `coverage_unknown`.  N is NOT
# read off the run it is asserted against.  It is the reviewed constant
# below, derived from the deck SOURCE (layout/scripts/ihp_deck_categories.py
# under this invocation's switches, plus the two data-dependent categories'
# stream facts from layout/scripts/ihp_deck_facts.py), and it is pinned to
# the deck's content hash: a different deck fails here until a human
# re-reviews the count, instead of being re-vouched automatically.
IHP_DECK_SHA256="0620b737538af7c86dfb7c6ca0ba3a38f8410b0d51412978ca977ea3df3fb693"
IHP_EXPECT_CATEGORIES=590
NATIVE_KLT_REV="c572046be644e0407f693f2410f3abb799d68a3a"
NATIVE_KLAYOUT_VERSION="0.30.12"
# `threads` is the only deck-var passed: it sets KLayout's worker count
# (ihp-sg13g2.drc, "Threads") and gates no rule; 2 keeps the run modest on a
# shared host.  Every rule-group switch stays at the deck's default.
NATIVE_DECK_VARS=(--deck-var threads=2)

# shellcheck source=layout/scripts/resolve_pdk.sh
source "${HERE}/scripts/resolve_pdk.sh"
resolve_ihp_pdk "for the native deck"
IHDECK="${PDK}/libs.tech/klayout/tech/drc/ihp-sg13g2.drc"
[[ -f "${IHDECK}" ]] || { echo "error: no ihp-sg13g2.drc under ${PDK}" >&2; exit 1; }
deck_sha="$(python3 -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "${IHDECK}")"
[[ "${deck_sha}" == "${IHP_DECK_SHA256}" ]] || {
  echo "error: ${IHDECK} is sha256:${deck_sha}, not the reviewed" \
       "sha256:${IHP_DECK_SHA256}.  The expected rule-category count" \
       "(${IHP_EXPECT_CATEGORIES}) was reviewed for that deck only; re-run" \
       "layout/scripts/ihp_deck_categories.py, re-review, and update both" \
       "constants together (PROVENANCE.md section 13)." >&2; exit 1; }

# The pinned native-run environment (scratch, gitignored; see the script).
NENV="${NATIVE_DRC_ENV:-${HERE}/build/native-drc-env}"
bash "${HERE}/scripts/native_drc_env.sh" "${NENV}"
KLT_N="${NENV}/klt/bin/klt"
NBIN="${SCRATCH}/native-bin"
mkdir -p "${NBIN}"
ln -sfn "${NATIVE_KLAYOUT:-${NENV}/bin/klayout}" "${NBIN}/klayout"
nkl_ver="$("${NBIN}/klayout" -v 2>/dev/null | awk '{print $2}')"
[[ "${nkl_ver}" == "${NATIVE_KLAYOUT_VERSION}" ]] || {
  echo "error: native-run KLayout is '${nkl_ver}', expected" \
       "${NATIVE_KLAYOUT_VERSION}" >&2; exit 1; }
nklt_rev="$("${NENV}/klt/bin/python" -c 'import json,importlib.metadata as m;print(json.loads(m.distribution("klayout-tools").read_text("direct_url.json"))["vcs_info"]["commit_id"])')"
[[ "${nklt_rev}" == "${NATIVE_KLT_REV}" ]] || {
  echo "error: native-run klt is revision ${nklt_rev}, expected ${NATIVE_KLT_REV}" >&2
  exit 1; }
echo "== native tools: $("${KLT_N}" --version 2>&1 | head -1) @ ${nklt_rev} / KLayout ${nkl_ver}"

native() {   # native <scratch-stem> [extra klt args...]; sets nrc
  local stem="$1"; shift
  nrc=0
  PATH="${NBIN}:${PATH}" "${KLT_N}" drc "${GDS}" --engine klayout \
    --deck-file "${IHDECK}" "${NATIVE_DECK_VARS[@]}" --format json "$@" \
    > "${SCRATCH}/${stem}.json" 2> "${SCRATCH}/${stem}.err" || nrc=$?
}

# The expected count, re-derived from the deck source every run and required
# to equal the reviewed constant.
echo "== ihp-native: static rule-category review of ihp-sg13g2.drc"
KLAYOUT_PATH="${KLSCRATCH}" klayout -zz -r "${HERE}/scripts/ihp_deck_facts.py" \
  -rd gds="${GDS}" -rd deck="${IHDECK}" -rd out="${SCRATCH}/ihp-facts.json" 2>&1 | filt
python3 "${HERE}/scripts/ihp_deck_categories.py" "${IHDECK}" \
  --facts "${SCRATCH}/ihp-facts.json" > "${SCRATCH}/ihp-categories.json"

echo "== ihp-native: klt drc --engine klayout --expect-rule-categories ${IHP_EXPECT_CATEGORIES}"
native ihp-record --expect-rule-categories "${IHP_EXPECT_CATEGORIES}"
echo "   run of record: exit ${nrc}"
rc_record=${nrc}
# Negative controls, all scratch.  The assertion is only evidence if it can
# fail: a wrong count, and the right count with one rule group gated off
# (ANGLE: 210 categories), must both refuse to produce any report; and the
# same run without the assertion must keep klt's conservative verdict.
N1=$((IHP_EXPECT_CATEGORIES + 1))
native ihp-ctl-wrong-count --expect-rule-categories "${N1}"
echo "   control, --expect-rule-categories ${N1}: exit ${nrc}"
rc_wrong=${nrc}
native ihp-ctl-gated-group --deck-var no_angle=true \
  --expect-rule-categories "${IHP_EXPECT_CATEGORIES}"
echo "   control, no_angle=true with the reviewed count: exit ${nrc}"
rc_gated=${nrc}
native ihp-ctl-no-assertion
echo "   control, no assertion: exit ${nrc}"
rc_none=${nrc}

# The native contract, enforced before anything is committed: the run of
# record is copied into layout/drc/ only if every check below holds, so a
# mismatched assertion, a partial or deck-error run, an unknown verdict or a
# new finding fails this script and leaves the committed report untouched.
python3 -I "${HERE}/scripts/drc_record.py" ihp-native \
    "${OUT}" "${SCRATCH}" "${GDS}" "${IHP_EXPECT_CATEGORIES}" \
    "${IHP_DECK_SHA256}" "${NATIVE_KLT_REV}" "${NATIVE_KLAYOUT_VERSION}" \
    "${rc_record}" "${rc_wrong}" "${rc_gated}" "${rc_none}" \
    "${NATIVE_KLAYOUT:+caller-supplied NATIVE_KLAYOUT binary}"

# ------------------------------------------------------------- assertions --
# The recorded verdict, asserted rather than described.  Any drift fails.
python3 -I "${HERE}/scripts/drc_record.py" assert-verdict "${OUT}"
