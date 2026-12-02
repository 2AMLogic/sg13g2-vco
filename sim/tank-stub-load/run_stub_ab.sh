#!/usr/bin/env bash
# Cold-start:  sim/tank-stub-load/run_stub_ab.sh
#
# Issue #420 tank-stub A/B: the passive differential tank with and without
# the two TopMetal1 edge-pin straps, small-signal AC, quantifying the f0 /
# Q / tuning-ratio shift the straps load onto the tank nodes.
# Every unit goes to the Spot batch fleet as a `klt sim` request (host rule:
# no hand-launched ngspice grids), submitted with --wait-for-capacity 600 so
# a full shared fleet drains instead of refusing the unit.
#
# Environment hooks: STUB_AB_ARGS, STUB_AB_LABEL, STUB_AB_MAKE_REQUESTS,
# STUB_AB_KLT (word-split) and STUB_AB_STORE (default sim/store-evidence.sh).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../_ab-runner.sh
source "${HERE}/../_ab-runner.sh"
run_ab_experiment "${HERE}" "run_stub_ab" "STUB_AB" \
  "klt" --wait-for-capacity 600
