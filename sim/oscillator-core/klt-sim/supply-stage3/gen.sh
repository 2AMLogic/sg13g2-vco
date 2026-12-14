#!/usr/bin/env bash
# Regenerates every input and request in this directory (issue #595). Pure text transforms; no simulation runs here.
# The stage-2 inputs it copies (the four bodies and two model includes) are regenerated first by ../supply-stage2-post79/gen.sh.
set -euo pipefail
cd "$(dirname "$0")"
../supply-stage2-post79/gen.sh > /dev/null
python3 gen_requests.py
sha256sum vco_core_body_rail*.spice
