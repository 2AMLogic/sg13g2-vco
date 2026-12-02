#!/usr/bin/env bash
# check-signoff.sh — keep the committed klt signoff verdict-of-record
# honest.
#
# Re-renders the T1-T4 tier report from the committed block manifest and
# the vendored design-evidence-tiers doc, then compares the fresh render
# byte-for-byte against signoff/t1-report.json. Any drift — a manifest
# citation whose artifact changed, a reworded checklist, a stale record —
# fails here instead of rotting. Refreshing the record is a deliberate
# act with a guarded entry point (it renders at the pin and only writes
# on a clean, gated render):
#
#   .github/scripts/regen-signoff.sh
#
# "Runs clean" follows docs/cli/signoff.md's exit-code contract: 0 (all
# T1 items met) and 3 (ran successfully, at least one item unmet) are
# both successful renders — an all-unmet report is a correct verdict,
# not a CI failure. Everything else (bad manifest, unparsable tiers doc,
# usage error) is a hard failure. The payload's own fields are the real
# gate (the doc's rule: "gate on status/tier, not the exit code"): the
# fresh render must parse, carry the expected block/kind, and contain no
# top-level error block.
#
# Simulation citations: manifest evidence under sim/**/records/ must be
# "current" per .github/scripts/record_currency.py (see the check below).
#
# T1 direction gate (issue #449): with --base REF, after the byte-drift
# check passes, the committed verdict is also compared against the
# merge-base's signoff/t1-report.json — any tier=="T1" item going
# met -> non-met (or disappearing), or a t1_met_count drop, fails even
# when the render is perfectly self-consistent. A deliberate regression
# (evidence legitimately retired) opts out via a commit-message trailer in
# merge-base..HEAD:
#
#   Allow-Signoff-Regression: <id[,id...]>: <non-empty reason>
#
# every regressed item id must be listed with a non-empty reason; see
# signoff/README.md. Without --base none of this runs (push-to-main CI
# keeps the bare form; PRs and the merge queue pass the base explicitly).
# Needs git only when --base is given.
#
# Requirements: python3, and klt on PATH at exactly the version in .github/klt-version
# (see signoff/README.md; regen-signoff.sh selects that release itself, so no
# host-wide install is needed). Headless — needs no PDK, no KLayout project, no network.

set -u

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BASE=""
BASE_EXPLICIT=0
while [ $# -gt 0 ]; do
  case "$1" in
    --root) [ $# -ge 2 ] || { echo "usage: $0 [--root DIR] [--base REF]" >&2; exit 2; }
            ROOT="$2"; shift 2 ;;
    --base) [ $# -ge 2 ] || { echo "usage: $0 [--root DIR] [--base REF]" >&2; exit 2; }
            BASE="$2"; BASE_EXPLICIT=1; shift 2 ;;
    *) echo "usage: $0 [--root DIR] [--base REF]" >&2; exit 2 ;;
  esac
done

MANIFEST="signoff/manifest.json"
TIERS_DOC="signoff/design-evidence-tiers.md"
RECORD="signoff/t1-report.json"

fail() {
  echo "FAIL: $1" >&2
  exit 1
}

# The pin lives in exactly one place: the sourced klt-pin.sh helper next to
# this script (not --root, which may be a throwaway tree). Assert mode: the
# checker grades only with the pinned release and never falls back.
# shellcheck source=./klt-pin.sh
. "$(cd "$(dirname "$0")" && pwd)/klt-pin.sh" || exit 1
klt_pin_read || exit 1
klt_pin_assert || exit 1

# The classifier and report gate live next to this script (not under --root);
# resolve them before the cd below so a relative $0 still works.
HERE="$(cd "$(dirname "$0")" && pwd)"
CLASSIFIER="$HERE/record_currency.py"
[ -f "$CLASSIFIER" ] || fail "missing $CLASSIFIER"
REPORT_GATE="$HERE/signoff_report.py"
[ -f "$REPORT_GATE" ] || fail "missing $REPORT_GATE"

cd "$ROOT" || fail "cannot cd to $ROOT"
[ -f "$MANIFEST" ] || fail "missing $MANIFEST"
[ -f "$TIERS_DOC" ] || fail "missing $TIERS_DOC"
[ -f "$RECORD" ] || fail "missing $RECORD"

tmp="$(mktemp)"
err="$(mktemp)"
basejson="$(mktemp)"
commitlog="$(mktemp)"
trap 'rm -f "$tmp" "$err" "$basejson" "$commitlog"' EXIT

# Fail-closed base resolution (issue #449): an explicit --base must be
# non-empty, resolve to a commit, share a merge-base with HEAD, and that
# merge-base must carry a valid signoff/t1-report.json. Any failure is a
# named error, never a silently skipped direction gate.
MB=""
if [ "$BASE_EXPLICIT" -eq 1 ]; then
  if [ -z "$BASE" ]; then
    fail "--base is empty (merge_group base_sha missing from the event?)"
  fi
  if ! git rev-parse --verify --quiet "$BASE^{commit}" >/dev/null 2>&1; then
    fail "base ref '$BASE' does not resolve to a commit (fetch it, e.g. fetch-depth: 0)"
  fi
  MB="$(git merge-base "$BASE" HEAD 2>/dev/null)" || MB=""
  if [ -z "$MB" ]; then
    fail "no merge-base between '$BASE' and HEAD (shallow clone?)"
  fi
  if ! git show "$MB:$RECORD" >"$basejson" 2>/dev/null; then
    fail "merge-base ${MB:0:12} has no $RECORD (cannot grade T1 direction)"
  fi
  if ! python3 -I "$REPORT_GATE" validate-base "$basejson"; then
    fail "merge-base ${MB:0:12} lacks a valid $RECORD"
  fi
  # Commit messages in merge-base..HEAD carry the opt-out trailers. Empty
  # range (base == HEAD) is fine: no trailers, and the compare below sees
  # identical reports.
  git log --format=%B "$MB..HEAD" >"$commitlog" 2>/dev/null || true
fi

klt signoff --manifest "$MANIFEST" --tiers-doc "$TIERS_DOC" --format json \
  >"$tmp" 2>"$err"
rc=$?

# Report payload gates before drift comparison: a failing manifest whose
# fresh render accidentally matches a stale committed record must still
# fail.
if ! python3 -I "$REPORT_GATE" validate-payload "$tmp"; then
  cat "$err" >&2
  fail "fresh render did not produce a valid sg13g2-vco/analog tier report"
fi

case "$rc" in
  0|3) ;;  # ran clean: all-met (0) or tier: null with unmet items (3)
  *) cat "$err" >&2; fail "klt signoff did not run clean (exit $rc) — 0 (all T1 met) and 3 (>=1 unmet) are both valid verdicts; any other exit is a broken manifest/doc" ;;
esac

# Simulation-record citations (issue #122): any manifest evidence file under
# sim/**/records/ must belong to exactly one record whose FRESHLY computed
# currency against design/vco.spice is "current" (and the committed
# sim/record-currency.json must match that fresh computation). This runs
# before the rendered-report comparison and is independent of it: a stale
# citation fails even when the render matches byte-for-byte. A DRC-only
# manifest has no such citation and is unaffected. See sim/README.md,
# "Record currency".
if ! python3 -I "$CLASSIFIER" --root "$ROOT" cite --manifest "$MANIFEST" >&2; then
  fail "the manifest cites a sim record that is not current against design/vco.spice (or the record-currency index is stale) — cite a current record, or refresh the index with: python3 .github/scripts/record_currency.py write"
fi

if cmp -s "$tmp" "$RECORD"; then
  python3 -I "$REPORT_GATE" summary "$RECORD" || fail "cannot summarize $RECORD"
  if [ "$BASE_EXPLICIT" -eq 1 ]; then
    # T1 direction gate (issue #449): the verdict of record may not lose
    # met T1 items against the merge-base report. Runs under python3 -I
    # with no bare asserts, so PYTHONOPTIMIZE cannot strip it.
    if ! python3 -I "$REPORT_GATE" check-direction "$basejson" "$RECORD" "$commitlog" "${MB:0:12}"; then
      fail "T1 direction regressed vs merge-base ${MB:0:12} of $BASE (details above)"
    fi
  fi
  exit 0
fi

echo "FAIL: signoff/t1-report.json does not match the fresh klt render — the verdict of record has drifted." >&2
echo "" >&2
echo "A manifest citation, the vendored tiers doc, or the klt pin changed" >&2
echo "without refreshing the record. Diff (committed vs fresh):" >&2
echo "" >&2
diff "$RECORD" "$tmp" >&2 || true
echo "" >&2
echo "If the change is deliberate, refresh the verdict of record and commit it:" >&2
echo "  .github/scripts/regen-signoff.sh" >&2
exit 1
