#!/usr/bin/env bash
# regen-signoff.sh — the one guarded, atomic regen entry point for
# signoff/t1-report.json (issue #360).
#
# The fence it replaced piped klt signoff's stdout straight into the record,
# and had two ways to destroy the verdict of record: a mismatched klt
# rendered a wrong record silently (exit 3 is a documented successful render
# with empty stderr, so nothing flagged it), and the redirect truncated the
# record before klt ran, so any failing render left a 0-byte file. This
# wrapper makes the wrong render impossible rather than undocumented:
#
#   1. runs python3 -I signoff/inventories.py --regen
#   2. renders the tier report to a temp file with the pinned tool
#      (ambient klt == .github/klt-version, else uvx; see klt-pin.sh)
#   3. accepts only the documented clean exits (0 or 3) and applies the
#      payload gates check-signoff.sh enforces plus the build-identity gate
#      (#368: the render must come from a clean release build at the pin's
#      tag — a --version string match alone is not a build match)
#   4. only then moves the temp file over signoff/t1-report.json
#
# A failed render leaves the committed record untouched.
#
# Upstream status of the redirect hazard (klayout-tools#5867, in the ledger):
# closed, and the fix is in the pin since 0.10.10 — `klt signoff --manifest
# ... -o FILE` writes the render to a file, atomically, only after a clean
# render. This wrapper keeps its render-to-a-temp-file form on purpose: it
# also regenerates the inventories and must run the payload and build-identity
# gates (step 3) BEFORE anything reaches the record path, which an -o aimed
# at signoff/t1-report.json would bypass.
#
# Usage: .github/scripts/regen-signoff.sh
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"

# shellcheck source=./klt-pin.sh
. "$HERE/klt-pin.sh"

klt_pin_read || exit 1
klt_pin_resolve || exit 1

REPORT_GATE="$HERE/signoff_report.py"
[ -f "$REPORT_GATE" ] || { echo "FAIL: missing $REPORT_GATE" >&2; exit 1; }

cd "$ROOT"

if ! python3 -I signoff/inventories.py --regen; then
  echo "FAIL: signoff/inventories.py --regen failed — signoff/t1-report.json left untouched" >&2
  exit 1
fi

tmp="$(mktemp)"
err="$(mktemp)"
trap 'rm -f "$tmp" "$err"' EXIT

rc=0
"${KLT_CMD[@]}" signoff --manifest signoff/manifest.json \
  --tiers-doc signoff/design-evidence-tiers.md --format json \
  >"$tmp" 2>"$err" || rc=$?

case "$rc" in
  0|3) ;;
  *)
    cat "$err" >&2
    echo "FAIL: klt signoff did not run clean (exit $rc) — 0 (all T1 met) and 3 (>=1 unmet) are the only successful renders; signoff/t1-report.json left untouched" >&2
    exit 1
    ;;
esac

if ! python3 -I "$REPORT_GATE" validate-payload "$tmp" \
  --require-release-pin "$KLT_PIN"
then
  cat "$err" >&2
  echo "FAIL: the fresh render failed the payload gates — signoff/t1-report.json left untouched" >&2
  exit 1
fi

mv "$tmp" signoff/t1-report.json
echo "OK: signoff/t1-report.json regenerated (render ran clean, exit $rc; tool: ${KLT_CMD[*]})"
