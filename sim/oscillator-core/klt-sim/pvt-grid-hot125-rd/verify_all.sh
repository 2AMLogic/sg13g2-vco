#!/usr/bin/env bash
# Verify every committed request of the #50 fleet run against what the fleet ran, and the engine
# equivalence of this run's units with the retained ngspice-46 values. PDK-free, simulator-free,
# network-free: reads only committed files. Exits non-zero on any mismatch.
#
#   sim/oscillator-core/klt-sim/pvt-grid-hot125-rd/verify_all.sh
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1           # sim/oscillator-core/klt-sim
V=pvt-grid-hot125-rd/verify_receipts.py
H=pvt-grid-hot125-rd
S=supply-stage2-post79
FAIL=0

echo "== corner requests: receipts vs committed requests and netlists"
python3 -I "$V" receipts 55 \
  $H/request-hot125-rd.json                   $H/evidence/grid/request-hot125-rd \
  $H/request-row8-bandcentre-nonhot.json      $H/evidence/grid/request-row8-bandcentre-nonhot \
  $H/request-probe2b-ns-rd-2ns.json            $H/evidence/grid/request-probe2b-ns-rd-2ns \
  $H/request-probe2b-ns-pdk-2ns.json           $H/evidence/grid/request-probe2b-ns-pdk-2ns \
  $S/request-stage2-rail2p970-tneg40p27.json   $S/evidence/request-stage2-rail2p970-tneg40p27 \
  $S/request-stage2-rail2p970-hot125-rd.json   $S/evidence/request-stage2-rail2p970-hot125-rd \
  $S/request-stage2-rail3p630-tneg40p27.json   $S/evidence/request-stage2-rail3p630-tneg40p27 \
  $S/request-stage2-rail3p630-hot125-rd.json   $S/evidence/request-stage2-rail3p630-hot125-rd || FAIL=1
# the probes: request-probe-*.json are the un-hinted decks as submitted; the probe-2 reports were
# produced by the "*.as-submitted.json" requests (before the engine pin was added to the pinned copies)
python3 -I "$V" receipts 55 \
  $H/request-probe-pdk27.json                  $H/evidence/probe/request-probe-pdk27 \
  $H/request-probe-rd125.json                  $H/evidence/probe/request-probe-rd125 \
  $H/request-probe-pdk27.json                  $H/evidence/probe-attempt1-client-0.10.1/request-probe-pdk27 \
  $H/request-probe-rd125.json                  $H/evidence/probe-attempt1-client-0.10.1/request-probe-rd125 \
  $H/request-probe2-ns-rd-2ns.as-submitted.json   $H/evidence/probe2-nodeset/request-probe2-ns-rd-2ns \
  $H/request-probe2-ns-pdk-2ns.as-submitted.json  $H/evidence/probe2-nodeset/request-probe2-ns-pdk-2ns \
  $H/request-probe2-ns-pdk-10ns.as-submitted.json $H/evidence/probe2-nodeset/request-probe2-ns-pdk-10ns \
  $H/request-probe2-ns-rd-10ns.as-submitted.json  $H/evidence/probe2-nodeset/request-probe2-ns-rd-10ns || FAIL=1

echo "== deck-list requests: each unit's deck_sha256 vs the committed deck"
args=()
for k in 1 2 3 4 5 6 7 8 9; do args+=("margin-decks/request-margin-$k.request.json" "margin-decks/evidence/margin/attach-$k.json"); done
# the four ladder probes were one-deck requests; their decks are byte-identical to the committed ones
for k in 1 2 3 4; do args+=("margin-decks/evidence/probe/request-margin-$k.request.json" "margin-decks/evidence/probe/report-$k.json"); done
python3 -I "$V" decks "${args[@]}" | awk '/^   OK/ { ok++; next } { print } END { print "   " ok+0 " units OK"; if (ok != 45) exit 1 }' || FAIL=1

echo "== ngspice-47 + nodeset vs the retained ngspice-46 values"
python3 -I "$H/compare_retained_46.py" || FAIL=1

if (( FAIL )); then echo "verify_all: FAIL"; exit 1; fi
echo "verify_all: OK"
