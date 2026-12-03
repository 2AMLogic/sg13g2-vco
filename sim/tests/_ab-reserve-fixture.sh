#!/usr/bin/env bash
# Simulator-free reservation, collection, and evidence-store checks for an A/B runner.
set -u
experiment=$1
runner=$2
prefix=$3
SRC="$(cd "$(dirname "$0")/.." && pwd)" || exit 1
T="$(mktemp -d)" || exit 1
trap 'rm -rf "$T"' EXIT
pass=0; fail=0
ok() { pass=$((pass + 1)); echo "ok   - $1"; }
bad() { fail=$((fail + 1)); echo "FAIL - $1"; }

# Keep the runner and its dependencies in the same layout as the source tree.
EXP="$T/sim/$experiment"
mkdir -p "$EXP" || exit 1
cp "$SRC/lib.sh" "$SRC/_ab-runner.sh" "$SRC/store-evidence.sh" "$T/sim/" || exit 1
cp "$SRC/$experiment/$runner" "$EXP/" || exit 1
export STORE_EVIDENCE_ROOT="$T" "${prefix}_STORE=$T/sim/store-evidence.sh"
cat > "$T/mkreq.py" <<'P'
import json, pathlib, sys
w = pathlib.Path(sys.argv[1]) / "v1" / "p1"
w.mkdir(parents=True)
(w / "tank.spice").write_text("* deck\n")
(w / "request.json").write_text("{}\n")
(w / "cell.json").write_text(json.dumps({"args": sys.argv[2:]}) + "\n")
P
cat > "$T/klt" <<'P'
#!/usr/bin/env bash
echo "$PWD" >> "${SUBMIT_LOG}"
echo '{"stub":true}'
P
chmod +x "$T/klt"
export SUBMIT_LOG="$T/submits.log"
export SIM_RECORD_TS=20260101-000000 SIM_RECORD_SHA=abc1234
export "${prefix}_MAKE_REQUESTS=$T/mkreq.py" "${prefix}_KLT=$T/klt"
run() { env "${prefix}_LABEL=$1" bash "$EXP/$runner" 2>"$T/stderr.$$.$BASHPID"; }

# 1. two runs, same label, frozen ts/commit -> distinct namespaces
r1="$(run cand14 | sed -n '/records\//p' | head -1)"
r2="$(run cand14 | sed -n '/records\//p' | head -1)"
if [ -n "$r1" ] && [ "$r1" != "$r2" ] && [ -d "$r1/reports" ] && [ -d "$r2/reports" ]; then
  ok "same label twice -> distinct record dirs"; else bad "distinct: '$r1' '$r2'"; fi
nw="$(ls "$T/sim/build/$experiment" | wc -l | tr -d ' ')"
[ "$nw" = 2 ] && ok "distinct work dirs" || bad "work dirs: $nw"

# 2. label recognizable and contained
case "$r1" in "$EXP"/records/20260101-000000-abc1234-*-cand14) ok "label kept as readable suffix, inside experiment dir";; *) bad "label shape: $r1";; esac
[ -s "$r1/reports/v1__p1.json" ] && [ -f "$r1/decks/v1__p1.spice" ] && ok "evidence written under record" || bad "evidence missing"

# Generator arguments split across lines and expand globs in the caller's directory.
touch "$T/one deck.deck" "$T/two.deck" || exit 1
if (
  cd "$T" || exit 1
  export "${prefix}_ARGS="$'--inputs *.deck\n--candidate demo'
  run genargs >/dev/null
) && grep -Fxq '{"args": ["--inputs", "one deck.deck", "two.deck", "--candidate", "demo"]}' \
       "$EXP"/records/*-genargs/decks/v1__p1.cell.json; then
  ok "generator received glob matches and arguments after a newline"
else
  bad "generator argument expansion changed"
fi

# 3. hostile labels rejected before any write or submission
before="$(find "$T/sim" | sort | md5sum)"; subs="$(wc -l < "$SUBMIT_LOG")"
for lbl in '../../escape' 'a/b' '.hidden' '-x' 'a..b' 'a b'; do
  if run "$lbl" >/dev/null; then bad "label '$lbl' accepted"; else ok "label '$lbl' rejected"; fi
done
[ "$(find "$T/sim" | sort | md5sum)" = "$before" ] && [ "$(wc -l < "$SUBMIT_LOG")" = "$subs" ] \
  && ok "rejected labels wrote/submitted nothing" || bad "rejected labels left traces"

# 4. concurrent runs never share paths
for i in 1 2 3 4; do ( run par > "$T/par.$i" ) & done
wait
n="$(cat "$T"/par.* | grep records/ | sort -u | wc -l | tr -d ' ')"
[ "$n" = 4 ] && ok "4 concurrent runs -> 4 distinct record dirs" || bad "concurrent distinct: $n"

# 5. conflicting allocation leaves pre-existing sentinels byte-identical
pre="20260101-000000-abc1234-deadbeef"
mkdir -p "$EXP/corners/$pre" "$EXP/records/$pre-cand14/decks" "$EXP/records/$pre-cand14/reports" \
         "$T/sim/build/$experiment/$pre-cand14"
for f in "$EXP/records/$pre-cand14/decks/v1__p1.spice" "$EXP/records/$pre-cand14/decks/v1__p1.request.json" \
         "$EXP/records/$pre-cand14/decks/v1__p1.cell.json" "$EXP/records/$pre-cand14/reports/v1__p1.json" \
         "$EXP/records/$pre-cand14/reports/v1__p1.err"; do echo "sentinel $f" > "$f"; done
sum_before="$(find "$EXP/records/$pre-cand14" -type f | sort | xargs md5sum)"
out="$(SIM_RECORD_SUFFIX=deadbeef run cand14 | grep records/ | head -1)"
sum_after="$(find "$EXP/records/$pre-cand14" -type f | sort | xargs md5sum)"
[ "$sum_before" = "$sum_after" ] && ok "sentinels byte-identical after conflicting allocation" || bad "sentinels changed"
[ -n "$out" ] && [ "$out" != "$EXP/records/$pre-cand14" ] && ok "conflict resolved to a fresh namespace" || bad "conflict out: '$out'"

# 6. reservation failure -> nonzero before any evidence write or submission
rm -rf "$T/sim/build" "$EXP/records"; rm -rf "$EXP/corners"; : > "$EXP/corners"
subs="$(wc -l < "$SUBMIT_LOG")"
if run cand14 >/dev/null; then bad "reservation failure returned 0"; else ok "reservation failure is nonzero"; fi
if [ ! -e "$EXP/records" ] && [ ! -e "$T/sim/build" ] && [ "$(wc -l < "$SUBMIT_LOG")" = "$subs" ]; then
  ok "no evidence written, no submission on reservation failure"; else bad "traces after reservation failure"; fi

# 7. Collection status for a batch of units supplied through the runner arguments.
cat > "$T/mkreq2.py" <<'P'
import sys, pathlib
for u in sys.argv[2].split(","):
    w = pathlib.Path(sys.argv[1]) / "v1" / u
    w.mkdir(parents=True)
    for f, c in (("tank.spice", "* deck\n"), ("request.json", "{}\n"), ("cell.json", "{}\n")):
        (w / f).write_text(c)
    if u.startswith("nocopy"):
        (w / "cell.json").unlink()
P
printf 'import sys\n' > "$T/mkempty.py"
cat > "$T/klt2" <<'P'
#!/usr/bin/env bash
u="$(basename "$PWD")"; echo "$u" >> "${SUBMIT_LOG}"
case "$u" in
  failempty*) echo "boom $u" >&2; exit 7;;
  failout*) echo '{"partial":true}'; echo "boom $u" >&2; exit 9;;
  noreport*) exit 0;;
  modelfail*) echo '{"status":"ok","units":[{"error":"device model failed"}]}'; exit 0;;
  *) echo '{"ok":true}';;
esac
P
chmod +x "$T/klt2"
export "${prefix}_MAKE_REQUESTS=$T/mkreq2.py" "${prefix}_KLT=$T/klt2"
runu() { # $1 = comma-separated units; sets RC OUT REC7
  rm -rf "$T/sim/build" "$EXP/records" "$EXP/corners"; : > "$SUBMIT_LOG"
  OUT="$(env "${prefix}_ARGS=$1" bash "$EXP/$runner" 2>"$T/err7")"; RC=$?
  REC7="$(printf '%s\n' "$OUT" | grep records/ | head -1)"
}
runu "good1,good2"; [ "$RC" = 0 ] && ok "all-success batch returns 0" || bad "all-success rc=$RC"
runu "failempty1"; [ "$RC" != 0 ] && [ ! -s "$REC7/reports/v1__failempty1.json" ] && grep -q boom "$REC7/reports/v1__failempty1.err" \
  && ok "client fail, empty stdout -> nonzero, stderr kept" || bad "failempty rc=$RC"
runu "failout1"; [ "$RC" != 0 ] && grep -q partial "$REC7/reports/v1__failout1.json" && grep -q boom "$REC7/reports/v1__failout1.err" \
  && ok "client fail, nonempty stdout -> nonzero, stdout+stderr kept" || bad "failout rc=$RC"
runu "noreport1"; [ "$RC" != 0 ] && ok "exit-0 client with empty report -> nonzero" || bad "noreport rc=$RC"
runu "nocopy1"; [ "$RC" != 0 ] && ! grep -q nocopy1 "$SUBMIT_LOG" \
  && ok "input-copy failure -> nonzero and unit not submitted" || bad "nocopy rc=$RC"
runu "good1,failempty1,nocopy1,failout1,good2"; n="$(grep -c . "$SUBMIT_LOG")"
if [ "$RC" != 0 ] && [ "$n" = 4 ] && ! grep -q nocopy1 "$SUBMIT_LOG" && grep -q good2 "$SUBMIT_LOG" \
   && printf '%s\n' "$OUT" | grep -q 'collection failures: 3'; then
  ok "mixed batch: other units attempted, 3 failures counted, nonzero"; else bad "mixed rc=$RC n=$n"; fi
export "${prefix}_MAKE_REQUESTS=$T/mkempty.py"
runu ""; [ "$RC" != 0 ] && [ ! -s "$SUBMIT_LOG" ] && ok "empty inventory -> nonzero, nothing submitted" || bad "empty rc=$RC"
export "${prefix}_MAKE_REQUESTS=$T/mkreq2.py"
runu "modelfail1"; [ "$RC" = 0 ] && grep -q "device model failed" "$REC7/reports/v1__modelfail1.json" \
  && ok "model failure inside successful report stays distinct (rc 0)" || bad "modelfail rc=$RC"

# 8. evidence store: raw outputs go to the artifact store after a clean collection;
# a store failure fails the run and writes no manifest (no byte fallback).
cat > "$T/klt3" <<'P'
#!/usr/bin/env bash
mkdir -p out && echo raw > out/result.out
echo '{"ok":true}'
P
chmod +x "$T/klt3"
cat > "$T/kltshim" <<'P'
#!/usr/bin/env bash
# `klt artifact put --manifest M FILE...`: records the file names in M.
[ "$1 $2" = "artifact put" ] || exit 0
[ "${3:-}" != "--help" ] || exit 0
shift 3; m="$1"; shift; printf '%s\n' "$@" > "$m"
P
chmod +x "$T/kltshim"; mkdir -p "$T/bin"; cp "$T/kltshim" "$T/bin/klt"
export "${prefix}_MAKE_REQUESTS=$T/mkreq2.py" "${prefix}_KLT=$T/klt3"
run8() { rm -rf "$T/sim/build" "$EXP/records" "$EXP/corners" "$T/manifests"
  OUT="$(env "$@" "${prefix}_ARGS=good1" bash "$EXP/$runner" 2>"$T/err8")"; RC=$?; }
run8 -u KLT_ARTIFACT_BROKER PATH="$T/bin:$PATH"
if [ "$RC" != 0 ] && [ ! -e "$T/manifests" ] && grep -q "KLT_ARTIFACT_BROKER is unset" "$T/err8"; then
  ok "broker unset -> runner nonzero, no manifest written"; else bad "broker-unset rc=$RC"; fi
run8 KLT_ARTIFACT_BROKER=http://broker.invalid PATH="$T/bin:$PATH"
m="$(ls "$T/manifests/artifacts/$experiment"-*.manifest.json 2>/dev/null)"
if [ "$RC" = 0 ] && [ -n "$m" ] && grep -q '__good1.out.tar.gz' "$m" \
   && ! grep -q 'out/result.out' "$m"; then
  ok "broker set -> per-unit .out.tar.gz archives stored, manifest written"; else bad "store-ok rc=$RC m='$m'"; fi
run8 KLT_ARTIFACT_BROKER=http://broker.invalid PATH="$T/bin:$PATH" "${prefix}_STORE=false"
[ "$RC" != 0 ] && grep -q "evidence store failed" "$T/err8" \
  && ok "failing store -> runner nonzero" || bad "store-fail rc=$RC"
mkdir -p "$T/badtar"
printf '#!/usr/bin/env bash\nexit 1\n' > "$T/badtar/tar"
chmod +x "$T/badtar/tar"
run8 KLT_ARTIFACT_BROKER=http://broker.invalid PATH="$T/badtar:$T/bin:$PATH"
if [ "$RC" != 0 ] && [ ! -e "$T/manifests" ] && grep -q "packing .* failed" "$T/err8"; then
  ok "packing failure -> runner nonzero, nothing stored"; else bad "pack-fail rc=$RC"; fi

# 9. default client invocation, capacity flags, and multiword KLT override:
# capture exact argv boundaries with fake uvx and klt first on PATH.
mkdir -p "$T/defbin"
for bin in uvx klt; do
  cat > "$T/defbin/$bin" <<P
#!/usr/bin/env bash
printf 'BACKEND=%s ARGV:' "\${KLT_SIM_BACKEND:-unset}" >> "\${ARGV_LOG}"
printf '<%s>' "$bin" "\$@" >> "\${ARGV_LOG}"
printf '\n' >> "\${ARGV_LOG}"
echo '{"ok":true}'
P
  chmod +x "$T/defbin/$bin"
done
case "$experiment" in
  bn-substrate-tank)
    exp_default='BACKEND=batch ARGV:<klt><sim><request.json><--backend><batch><--format><json><-o><out>'
    multi_klt='uvx --from klayout-tools==0.6.0 klt'
    exp_multi='BACKEND=batch ARGV:<uvx><--from><klayout-tools==0.6.0><klt><sim><request.json><--backend><batch><--format><json><-o><out>'
    ;;
  tank-stub-load)
    exp_default='BACKEND=batch ARGV:<klt><sim><request.json><--backend><batch><--wait-for-capacity><600><--format><json><-o><out>'
    multi_klt="$T/defbin/uvx --custom-opt val klt"
    exp_multi='BACKEND=batch ARGV:<uvx><--custom-opt><val><klt><sim><request.json><--backend><batch><--wait-for-capacity><600><--format><json><-o><out>'
    ;;
  *) echo "unknown experiment: $experiment" >&2; exit 2 ;;
esac
export ARGV_LOG="$T/argv.log"
run9() {
  rm -rf "$T/sim/build" "$EXP/records" "$EXP/corners"; : > "$ARGV_LOG"
  OUT="$(env -u KLT_SIM_BACKEND "$@" "${prefix}_ARGS=good1" bash "$EXP/$runner" 2>"$T/err9")"; RC=$?
}
run9 -u "${prefix}_KLT" PATH="$T/defbin:$PATH"
got="$(cat "$ARGV_LOG")"
if [ "$RC" = 0 ] && [ "$got" = "$exp_default" ]; then
  ok "default client argv and boundaries match ($experiment)"
else
  bad "default client argv rc=$RC got='$got' expected='$exp_default'"
fi
run9 "${prefix}_KLT=$multi_klt" PATH="$T/defbin:$PATH"
got="$(cat "$ARGV_LOG")"
if [ "$RC" = 0 ] && [ "$got" = "$exp_multi" ]; then
  ok "multiword ${prefix}_KLT override preserves argv boundaries"
else
  bad "multiword override rc=$RC got='$got' expected='$exp_multi'"
fi

echo "passed=$pass failed=$fail"
[ "$fail" -eq 0 ]
