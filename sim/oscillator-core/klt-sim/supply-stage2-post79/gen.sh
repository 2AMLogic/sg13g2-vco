#!/usr/bin/env bash
# Regenerates every input and request in this directory. Pure text transforms and byte copies; no
# simulation runs here. The stage-1 inputs it starts from are regenerated first by
# ../pvt-grid-hot125-rd/gen.sh (which also checks them against the graded -40/27 C re-measure's);
# gen_requests.py then derives the four bodies and checks each by undoing its declared edits.
#
#   vco_core_body_rail{2p970,3p630}.spice         the stage-1 PDK body with VSUP and the startup .ic moved to
#                                                 the sub-corner rail (exactly osc_render's two edits)
#   vco_core_body_rail{2p970,3p630}_rd125.spice   the same on the ruled 'rd' varactor (the 125 C units)
#   sg13g2_inductor_em.spice, svar_rd125.spice    byte copies of the stage-1 run's
#   request-stage2-rail<R>-{tneg40p27,hot125-rd}.json
set -euo pipefail
cd "$(dirname "$0")"
../pvt-grid-hot125-rd/gen.sh > /dev/null
python3 gen_requests.py
sha256sum vco_core_body_rail*.spice
