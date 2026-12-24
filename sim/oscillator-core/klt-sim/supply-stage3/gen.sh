#!/usr/bin/env bash
# Regenerates every input and request in this directory (issue #595). Pure text transforms; no simulation runs here.
# The stage-2 inputs it starts from are regenerated first by ../supply-stage2-post79/gen.sh and must come out
# byte-identical: stage 3 reads them and never changes them. gen_requests.py then writes
#
#   svar_overlay.spice            stage 2's svar_rd125.spice on the sanctioned `vj = 0.3357` card (issue #628)
#   vco_core_body_rail{2p970,3p630}.spice   the stage-2 PDK bodies with the 32 varactors on svar_loc and the overlay include
#   request-stage3-rail<R>-{tneg40p27,hot125}.json
#
# and check_decks.py refuses the result unless every request's deck closure carries the overlay and nothing else.
set -euo pipefail
cd "$(dirname "$0")"
../supply-stage2-post79/gen.sh > /dev/null
python3 gen_requests.py
python3 -I check_decks.py --quiet request-stage3-*.json
sha256sum svar_overlay.spice vco_core_body_rail*.spice
