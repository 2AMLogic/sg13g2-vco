#!/usr/bin/env bash
# Self-test for the friction-ledger gate (issue #146). Each case builds a
# throwaway tree; a gate that cannot fail is no gate. Stdlib python3 only.
#
#   1. clean tree                          -> passes
#   2. citation with no ledger entry       -> FAILS (both citation forms)
#   3. entry with a missing workaround     -> FAILS
#   4. stale klt_version_verified          -> FAILS; reverified == pin passes
#   5. sim/**/records/ citation            -> read (uncovered fails, covered
#                                             passes) and never rewritten
#   6. the real tree                       -> passes
#   7. git-only enumeration: a non-git tree -> setup error; an uncited
#                                             citation in an untracked file
#                                             passes, in a tracked file fails
#   8. installed Loom copies outside .loom/ (.claude/commands/loom/,
#      .agents/skills/loom-*/) are vendored, not authored: an uncited
#      citation there passes, the same citation in an authored sibling
#      under .claude/ or .agents/ still fails (issue #621)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
CHECKER="$HERE/check-klt-friction.sh"
pass=0; fail=0
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# Built by concatenation so this file is not itself a citation.
UP="klayout-""tools"

run_case() { # name expect(0|1|2) tree
  local got=0
  "$CHECKER" --root "$3" >/dev/null 2>&1 || got=$?
  if [ "$got" -eq "$2" ]; then echo "PASS: $1"; pass=$((pass + 1))
  else echo "FAIL: $1 (expected $2, got $got)" >&2; fail=$((fail + 1)); fi
}

# mk <dir> <version-in-ledger> [extra-entry-json]
mk() {
  local d="$1" ver="$2" extra="${3:-}"
  mkdir -p "$d/.github" "$d/layout" "$d/sim/x/records"
  echo "0.6.0" > "$d/.github/klt-version"
  echo "# helper" > "$d/layout/helper.sh"
  printf 'see %s#7 and %s/issues/8\n' "$UP" "$UP" > "$d/layout/NOTES.md"
  printf 'unrelated #99 text\n' > "$d/layout/other.md"
  cat > "$d/.github/klt-friction-ledger.json" <<JSON
{"schema": 1, "entries": [
 {"number": 7, "gap": "g7", "status": "open", "status_checked_on": "2026-10-09",
  "klt_version_verified": "$ver", "workarounds": ["layout/helper.sh"]},
 {"number": 8, "gap": "g8", "status": "closed", "status_checked_on": "2026-10-09",
  "klt_version_verified": "0.6.0", "workarounds": []}${extra:+,
 $extra}
]}
JSON
  git -C "$d" init -q
  git -C "$d" add -A
}

stage() { git -C "$1" add -A; }

# run_tracked_case <name> <expect(0|1|2)> <tree> <path>...: run_case, but
# only once git lists every <path>, so a pass cannot come from an ignored or
# untracked file.
run_tracked_case() {
  local p
  for p in "${@:4}"; do
    if ! git -C "$3" ls-files --error-unmatch -- "$p" >/dev/null 2>&1; then
      echo "FAIL: $1 ($p is not tracked)" >&2; fail=$((fail + 1)); return
    fi
  done
  run_case "$1" "$2" "$3"
}

cite() { printf 'upstream incident %s#7882\n' "$UP" > "$1"; }

mk "$TMP/clean" 0.6.0
run_case "clean tree passes" 0 "$TMP/clean"

mk "$TMP/uncited-hash" 0.6.0
printf 'new gap %s#9\n' "$UP" >> "$TMP/uncited-hash/layout/other.md"
run_case "uncited #N citation fails" 1 "$TMP/uncited-hash"

mk "$TMP/uncited-url" 0.6.0
printf 'https://github.com/2AMLogic/%s/issues/10\n' "$UP" >> "$TMP/uncited-url/layout/other.md"
run_case "uncited /issues/N citation fails" 1 "$TMP/uncited-url"

mk "$TMP/nopath" 0.6.0 '{"number": 11, "gap": "g", "status": "open", "status_checked_on": "2026-10-09", "klt_version_verified": "0.6.0", "workarounds": ["layout/gone.sh"]}'
run_case "missing workaround path fails" 1 "$TMP/nopath"

mk "$TMP/stale" 0.5.0
run_case "stale verification version fails" 1 "$TMP/stale"

mk "$TMP/reverified" 0.5.0
sed -i 's/"klt_version_verified": "0.5.0"/"klt_version_verified": "0.5.0", "reverified": "0.6.0"/' \
  "$TMP/reverified/.github/klt-friction-ledger.json"
run_case "stale but reverified at the pin passes" 0 "$TMP/reverified"

mk "$TMP/bumped" 0.6.0
echo "0.7.0" > "$TMP/bumped/.github/klt-version"
run_case "pin bump makes every entry stale" 1 "$TMP/bumped"

mk "$TMP/rec-bad" 0.6.0
printf 'frozen: %s#12\n' "$UP" > "$TMP/rec-bad/sim/x/records/r.md"
stage "$TMP/rec-bad"
run_case "uncovered citation inside sim records fails" 1 "$TMP/rec-bad"

mk "$TMP/rec-ok" 0.6.0
printf 'frozen: %s#8\n' "$UP" > "$TMP/rec-ok/sim/x/records/r.md"
stage "$TMP/rec-ok"
before="$(cksum < "$TMP/rec-ok/sim/x/records/r.md")"
run_case "covered citation inside sim records passes" 0 "$TMP/rec-ok"
after="$(cksum < "$TMP/rec-ok/sim/x/records/r.md")"
if [ "$before" = "$after" ]; then echo "PASS: records file untouched"; pass=$((pass + 1))
else echo "FAIL: records file was modified" >&2; fail=$((fail + 1)); fi

mk "$TMP/bad-json" 0.6.0
echo '{' > "$TMP/bad-json/.github/klt-friction-ledger.json"
run_case "malformed ledger is a setup error" 2 "$TMP/bad-json"

# Case 7: the gate must enumerate with git only, like its sibling gates.
# scratch.md is written after mk()'s git add -A, so it is untracked.
mk "$TMP/non-git" 0.6.0
rm -rf "$TMP/non-git/.git"
run_case "non-git tree is a setup error" 2 "$TMP/non-git"

mk "$TMP/untracked-cited" 0.6.0
printf 'scratch gap %s#13\n' "$UP" > "$TMP/untracked-cited/layout/scratch.md"
run_case "uncited citation in untracked file passes" 0 "$TMP/untracked-cited"

mk "$TMP/tracked-cited" 0.6.0
printf 'scratch gap %s#13\n' "$UP" > "$TMP/tracked-cited/layout/scratch.md"
stage "$TMP/tracked-cited"
run_case "same uncited citation in tracked file fails" 1 "$TMP/tracked-cited"

# Case 8: Loom installs copies of its upstream documents outside .loom/
# (issue #621). An upstream issue they name is Loom's own cross-repo
# reference, not a gap this block hit, so it needs no ledger entry. The skip
# stops at those two roots, so the identical citation in an authored sibling
# under .claude/ or .agents/ must still fail.
VENDORED=( ".claude/commands/loom/champion-pr-merge.md"
  ".agents/skills/loom-champion/references/champion-pr-merge-part10.md" )
i=0
for p in "${VENDORED[@]}"; do
  i=$((i + 1)); d="$TMP/vendored-$i"
  mk "$d" 0.6.0
  mkdir -p "$d/$(dirname "$p")"; cite "$d/$p"; stage "$d"
  run_tracked_case "uncited citation in vendored $p passes" 0 "$d" "$p"
done

AUTHORED=( ".claude/notes.md"
  ".claude/commands/notes.md"
  ".claude/commands/loomtools/notes.md"
  ".agents/skills/notes.md"
  ".agents/skills/repo-tidy/SKILL.md"
  ".agents/skills/loomtools/SKILL.md"
  ".agents/skills/loom-champion.md"
  "vendor/.claude/commands/loom/notes.md" )
i=0
for p in "${AUTHORED[@]}"; do
  i=$((i + 1)); d="$TMP/authored-$i"
  mk "$d" 0.6.0
  mkdir -p "$d/$(dirname "$p")"; cite "$d/$p"; stage "$d"
  run_tracked_case "same citation in authored $p fails" 1 "$d" "$p"
done

mk "$TMP/vendored-mixed" 0.6.0
for p in "${VENDORED[@]}"; do
  mkdir -p "$TMP/vendored-mixed/$(dirname "$p")"; cite "$TMP/vendored-mixed/$p"
done
cite "$TMP/vendored-mixed/.claude/notes.md"
stage "$TMP/vendored-mixed"
err="$("$CHECKER" --root "$TMP/vendored-mixed" 2>&1 >/dev/null)"; got=$?
vendored_grep=(-e "${VENDORED[0]}" -e "${VENDORED[1]}")
if [ "$got" -eq 1 ] && printf '%s\n' "$err" | grep -qF '.claude/notes.md' \
  && ! printf '%s\n' "$err" | grep -qF "${vendored_grep[@]}"; then
  echo "PASS: authored-path failure names no vendored copy"; pass=$((pass + 1))
else
  echo "FAIL: authored-path failure names no vendored copy (exit $got)" >&2
  fail=$((fail + 1))
fi

run_case "real tree passes" 0 "$ROOT"

echo "test-check-klt-friction: $pass passed, $fail failed"
[ "$fail" -eq 0 ]
