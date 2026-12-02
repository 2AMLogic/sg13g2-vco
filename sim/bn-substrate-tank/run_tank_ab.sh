#!/usr/bin/env bash
# Cold-start:  sim/bn-substrate-tank/run_tank_ab.sh
#
# Issue #79 tank A/B: varactor bn tied to the tank node (pre-#79) vs to 0
# (post-#79), on the passive differential tank, small-signal AC.
# Every unit goes to the Spot batch fleet as a `klt sim` request (host rule:
# no hand-launched ngspice grids).  Requests are submitted one per
# (variant, mos corner, Vctrl); each carries its own process x temperature
# matrix.  The default client stays klayout-tools==0.6.0 in a throwaway uvx
# environment without --wait-for-capacity (0.6.0 does not accept that flag;
# migrating the default client is tracked in #457).
#
# Environment hooks: TANK_AB_ARGS, TANK_AB_LABEL, TANK_AB_MAKE_REQUESTS,
# TANK_AB_KLT (word-split) and TANK_AB_STORE (default sim/store-evidence.sh).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../_ab-runner.sh
source "${HERE}/../_ab-runner.sh"
run_ab_experiment "${HERE}" "run_tank_ab" "TANK_AB" \
  "uvx --from klayout-tools==0.6.0 klt"
