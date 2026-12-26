# Source me:  source "${SIM_DIR}/lib.sh"
#
# Shared scaffolding for the sim/*/run_*.sh experiment scripts
# (sim/tank-characterization/run_pvt_sweep.sh, sim/inductor-model/run_model_check.sh,
# sim/varactor-characterization/run_varactor_sweep.sh,
# sim/oscillator-core/run_pvt_sweep.sh + run_pilot_grid.sh + run_method_check.sh).
# These are legitimate, distinct experiments -- this file exists
# because the bash *scaffolding* around them (hashing, record-ID minting, a
# scratch ngspice workdir, pulling a scalar out of a .meas log) was
# byte-identical between them, not because the experiments themselves should
# be merged. See issue #16 for the duplication this replaces.
#
# Deliberately does NOT source sim/env.sh and must not gain any
# PDK-resolution dependency: sim/inductor-model/run_model_check.sh's "only
# needs ngspice (and bash, and awk) on PATH -- no PDK install required"
# property depends on that (see its own header comment). Callers that DO need
# the PDK (sim/tank-characterization/run_pvt_sweep.sh) source sim/env.sh
# themselves, separately from this file.
#
# This file is sourced, not executed, so it has no shebang; the directive
# below tells shellcheck which dialect to assume.
# shellcheck shell=bash
#
# Bash-3.2 clean throughout, on purpose: macOS still ships bash 3.2 as
# /bin/bash, and spec/review-bar.md item 1 forbids a "one-command cold start"
# that silently needs a newer bash. No `declare -A`, no bash-4+ builtins or
# parameter expansions.

# require_local_grid_ok <point-count>
# Guard for the multi-point grid scripts that run every point as a serial
# local `ngspice -b` (issue #160). On a fleet-dispatched worker
# KLT_SIM_BACKEND is exported (batch) and hand-launched local grids are
# disallowed; the grid belongs in a `klt sim` request. Refuses (status 1,
# message on stderr) when KLT_SIM_BACKEND is set, is not "local", and
# <point-count> > 1. Single-unit runs always pass. SIM_ALLOW_LOCAL_GRID=1
# is the explicit opt-in; the caller records it with local_grid_record_note.
# Needs only env vars (PDK-free).
require_local_grid_ok() {
  local n="${1:-}" backend="${KLT_SIM_BACKEND:-}"
  case "${n}" in ''|*[!0-9]*) echo "require_local_grid_ok: point-count must be a non-negative integer, got '${n}'" >&2; return 2 ;; esac
  [ "${n}" -gt 1 ] || return 0
  case "${backend}" in ''|local) return 0 ;; esac
  [ "${SIM_ALLOW_LOCAL_GRID:-}" != 1 ] || return 0
  echo "error: refusing a local ${n}-point grid: KLT_SIM_BACKEND='${backend}' says grids go to the fleet." >&2
  echo "       Express the grid as a \`klt sim\` request; see sim/oscillator-core/klt-sim/README.md" >&2
  echo "       for the request path and its known gaps. To run locally anyway, set SIM_ALLOW_LOCAL_GRID=1" >&2
  echo "       (recorded in the narrative record header)." >&2
  return 1
}

# local_grid_record_note
# Print a markdown bullet for the narrative record header naming the backend
# context, and flagging an explicit SIM_ALLOW_LOCAL_GRID=1 override. Always
# prints one line so every record states where it was produced.
local_grid_record_note() {
  local backend="${KLT_SIM_BACKEND:-}"
  case "${backend}" in
    ''|local) echo "- **Execution backend**: local serial \`ngspice -b\` (KLT_SIM_BACKEND=${backend:-unset})" ;;
    *)
      if [ "${SIM_ALLOW_LOCAL_GRID:-}" = 1 ]; then
        echo "- **Execution backend**: local serial \`ngspice -b\`, **OVERRIDE**: SIM_ALLOW_LOCAL_GRID=1 with KLT_SIM_BACKEND=${backend} exported (the fleet backend was bypassed on purpose)"
      else
        echo "- **Execution backend**: local serial \`ngspice -b\` (KLT_SIM_BACKEND=${backend})"
      fi ;;
  esac
}

# sha256_of <file>
# Print the sha256 digest of a file, or "unavailable" if neither shasum nor
# sha256sum is on PATH.
sha256_of() {
  if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1" | awk '{print $1}'
  elif command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'
  else echo "unavailable"; fi
}

# snapshot_source <src> <dest>
# Copy <src> to <dest> and print the sha256 of the COPY. The caller must derive
# from <dest>, not <src>: the recorded hash then names the bytes actually
# consumed even if <src> is edited mid-run (issue #122). Fails if the copy is
# not byte-identical to <src> at copy time or no hasher is available.
snapshot_source() {
  local src="$1" dest="$2" h
  mkdir -p "$(dirname "${dest}")" || return 1
  cp "${src}" "${dest}" || return 1
  cmp -s "${src}" "${dest}" || { echo "snapshot_source: ${src} changed while being copied" >&2; return 1; }
  h="$(sha256_of "${dest}")"
  [ "${h}" != "unavailable" ] || { echo "snapshot_source: no sha256 tool on PATH" >&2; return 1; }
  echo "${h}"
}

# assert_source_unchanged <src> <sha256>
# Fail (status 1, message on stderr) if <src> no longer hashes to <sha256>,
# i.e. it was edited between snapshot_source and now.
assert_source_unchanged() {
  local now
  now="$(sha256_of "$1")"
  if [ "${now}" != "$2" ]; then
    echo "error: $1 changed during the run (captured ${2}, now ${now});" >&2
    echo "       the recorded source provenance would not describe this run -- re-run." >&2
    return 1
  fi
}

# ---------------------------------------------------------------------------
# Input bundles: stable copies of model inputs (issue #133)
# ---------------------------------------------------------------------------
#
# snapshot_source protects the ONE design file a run derives its devices
# from. A long run also consumes model libraries (with their nested
# .include/.lib references), a non-PDK model file, a compiled OSDI binary and
# a simulator init file -- all by PATH, every time a deck is simulated. The
# helpers below extend the same idiom to that whole set: copy every input,
# including the transitive closure of its SPICE references, into a private
# bundle ONCE, record the sha256 of each COPY in a tab-separated manifest,
# and let callers render decks against the bundle. A live file edited after
# capture then cannot reach a later point, and every recorded digest names
# bytes the run actually consumed. They are generic (no PDK, no oscillator
# knowledge); sim/oscillator-core/osc_bench.sh decides WHAT to capture.
#
# Manifest format, one line per captured file (tab-separated):
#   <role> <bundle-relative path> <sha256 of the copy> <original path>
# Bash-3.2 clean like the rest of this file.

# input_refs <spice-file>
# Print the file argument of every .include / .inc / .lib REFERENCE in a
# SPICE file, one per line, quotes stripped. A `.lib <name>` line with a single
# argument is a section HEADER (closed by .endl), not a reference, and is
# skipped; `.lib <file> <section>` is a reference. Comment lines and inline
# `$`/`;` comments are ignored. Every section is scanned, selected or not, so
# the closure is a superset of what any one corner loads.
input_refs() {
  awk '
    { line = $0; sub(/\r$/, "", line) }
    line ~ /^[ \t]*\*/ { next }
    {
      sub(/[ \t]+[$;].*$/, "", line)
      n = split(line, a, /[ \t]+/)
      i = 1; while (i <= n && a[i] == "") i++
      if (i > n) next
      kw = tolower(a[i])
      if (kw != ".include" && kw != ".inc" && kw != ".lib") next
      args = 0
      for (j = i + 1; j <= n; j++) if (a[j] != "") { args++; if (args == 1) f = a[j] }
      if (args == 0) next
      if (kw == ".lib" && args < 2) next
      gsub(/^["\047]|["\047]$/, "", f)
      print f
    }' "$1"
}

# resolve_input_ref <including-dir-rel> <ref>
# Resolve a reference found in a file at <including-dir-rel> (relative to the
# capture root, "." for the root itself) the way ngspice does -- relative to
# the INCLUDING file's directory -- and print the normalized root-relative
# path. Fails (status 1, message on stderr) for an absolute path, a ~ path, or
# one that climbs out of the capture root: such a reference cannot be served
# from a private copy without rewriting bytes, so it is refused rather than
# silently left pointing at the live file.
resolve_input_ref() {
  local dir="$1" ref="$2"
  case "${ref}" in
    /*|"~"*) echo "resolve_input_ref: '${ref}' is an absolute or home-relative path; it cannot be captured without rewriting the file that names it" >&2; return 1 ;;
  esac
  awk -v p="${dir}/${ref}" 'BEGIN {
    n = split(p, s, "/"); m = 0
    for (i = 1; i <= n; i++) {
      if (s[i] == "" || s[i] == ".") continue
      if (s[i] == "..") { if (m == 0) { bad = 1; break } m--; continue }
      o[++m] = s[i]
    }
    if (bad || m == 0) exit 1
    out = o[1]; for (i = 2; i <= m; i++) out = out "/" o[i]
    print out
  }' || { echo "resolve_input_ref: '${ref}' (from '${dir}') leaves the capture root" >&2; return 1; }
}

# capture_input_file <src> <bundle> <bundle_rel> <manifest> <role>
# Snapshot ONE file into <bundle>/<bundle_rel> (snapshot_source: the digest is
# of the copy) and append its manifest line. For inputs with no SPICE
# references of their own (a compiled OSDI binary, an init file).
capture_input_file() {
  local src="$1" bundle="$2" rel="$3" manifest="$4" role="$5" h
  [ -f "${src}" ] || { echo "capture_input_file: ${src} does not exist" >&2; return 1; }
  h="$(snapshot_source "${src}" "${bundle}/${rel}")" || return 1
  printf '%s\t%s\t%s\t%s\n' "${role}" "${rel}" "${h}" "${src}" >> "${manifest}"
}

# capture_input_closure <src_root> <bundle> <subdir> <manifest> <role> <root_rel>...
# Snapshot each <root_rel> (relative to <src_root>) and, transitively, every
# file its .include/.lib references name, into <bundle>/<subdir>/ with the
# directory layout preserved -- so relative references inside the copies
# resolve to other copies, never back to <src_root>. References are parsed
# out of the CAPTURED bytes, so the closure is the closure of what the run
# will read. A missing root or nested dependency, or a reference that leaves
# <src_root>, fails the capture (status 1) naming the file that referenced it;
# callers capture before the first simulation, so that is a pre-simulation
# failure, never a mid-grid "unknown subckt".
capture_input_closure() {
  local src_root="$1" bundle="$2" sub="$3" manifest="$4" role="$5"
  shift 5
  local queue="${bundle}/.${sub}.queue" seen="${bundle}/.${sub}.seen"
  local i=0 line rel from ref dep
  mkdir -p "${bundle}/${sub}" || return 1
  : > "${seen}"; : > "${queue}"
  for rel in "$@"; do printf '%s\t%s\n' "${rel}" "(capture root)" >> "${queue}"; done
  while :; do
    i=$((i + 1))
    line="$(sed -n "${i}p" "${queue}")"
    [ -n "${line}" ] || break
    rel="${line%%	*}"; from="${line#*	}"
    grep -Fxq -- "${rel}" "${seen}" && continue
    printf '%s\n' "${rel}" >> "${seen}"
    if [ ! -f "${src_root}/${rel}" ]; then
      echo "capture_input_closure: missing dependency ${src_root}/${rel} (referenced from ${from})" >&2
      return 1
    fi
    capture_input_file "${src_root}/${rel}" "${bundle}" "${sub}/${rel}" "${manifest}" "${role}" || return 1
    while IFS= read -r ref; do
      dep="$(resolve_input_ref "$(dirname "${rel}")" "${ref}")" || {
        echo "capture_input_closure: unusable reference '${ref}' in ${src_root}/${rel}" >&2
        return 1
      }
      printf '%s\t%s\n' "${dep}" "${src_root}/${rel}" >> "${queue}"
    done < <(input_refs "${bundle}/${sub}/${rel}")
  done
  rm -f "${queue}" "${seen}"
}

# input_bundle_sha <manifest> <bundle_rel>
# Print the captured sha256 of one bundle entry; fail if it was never captured.
input_bundle_sha() {
  awk -F'\t' -v r="$2" '$2 == r { print $3; found = 1; exit } END { exit found ? 0 : 1 }' "$1" || {
    echo "input_bundle_sha: ${2} is not in the captured bundle (${1})" >&2
    return 1
  }
}

# verify_input_bundle <bundle> <manifest>
# Re-hash every manifest entry inside <bundle>. Prints one line per entry
# that is missing or no longer matches its captured digest, and fails if
# there is any (or if the manifest is empty).
verify_input_bundle() {
  local bundle="$1" manifest="$2" role rel sha now bad=0 n=0
  [ -s "${manifest}" ] || { echo "verify_input_bundle: manifest ${manifest} missing or empty" >&2; return 1; }
  while IFS='	' read -r role rel sha _; do
    n=$((n + 1))
    if [ ! -f "${bundle}/${rel}" ]; then
      echo "verify_input_bundle: ${rel} (${role}) is missing from the bundle" >&2; bad=1; continue
    fi
    now="$(sha256_of "${bundle}/${rel}")"
    if [ "${now}" != "${sha}" ]; then
      echo "verify_input_bundle: ${rel} (${role}) changed after capture (captured ${sha}, now ${now})" >&2; bad=1
    fi
  done < "${manifest}"
  [ "${n}" -gt 0 ] && [ "${bad}" -eq 0 ]
}

# apply_svaricap_vj_overlay <bundle> <models_subdir> <manifest>
# The sanctioned run-local PDK model overlay (issue #95; sim/tools/svaricap_overlay.py
# holds the one implementation, sim/README.md "Model overlay policy" the rationale).
# Patches ONLY `vj = 0.1` -> `vj = 0.3357` in the two svaricap libraries of the
# PRIVATE copy at <bundle>/<models_subdir>, exactly as IHP-Open-PDK PR #1102
# did upstream. Fails closed (status 1, nothing modified) unless both files are
# present with the v0.3.0 digests and the card text occurs exactly once; a
# file already carrying the fix is refused, never double-patched. Call it after
# capture_input_closure and before the bundle is made read-only. It rewrites
# the patched files' manifest digests to the OVERLAID bytes, and writes
# <bundle>/overlay/svaricap-vj.json (original + overlaid digests, upstream
# issue/PR/merge commit), captured in the manifest with role model-overlay.
# $PDK_ROOT is never touched: only bundle copies are written.
_SVARICAP_OVERLAY_PY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/svaricap_overlay.py"
apply_svaricap_vj_overlay() {
  local bundle="$1" sub="$2" manifest="$3" out newman jsonf
  local spec_args=()
  [ -n "${SVARICAP_OVERLAY_SPEC:-}" ] && spec_args=(--spec "${SVARICAP_OVERLAY_SPEC}")  # self-test hook only
  out="$(python3 -I "${_SVARICAP_OVERLAY_PY}" apply "${bundle}/${sub}" ${spec_args[@]+"${spec_args[@]}"})" || {
    echo "apply_svaricap_vj_overlay: refused; no simulation may use these svaricap models." >&2
    return 1
  }
  newman="$(awk -F'\t' -v OFS='\t' -v sub_="${sub}/" -v res="${out}" '
    BEGIN { n = split(res, L, "\n"); for (i = 1; i <= n; i++) { split(L[i], f, "\t"); post[sub_ f[1]] = f[3] } }
    ($2 in post) { $3 = post[$2]; hit[$2] = 1 }
    { print }
    END { for (k in post) if (!(k in hit)) exit 1 }' "${manifest}")" || {
    echo "apply_svaricap_vj_overlay: a patched model is missing from the manifest" >&2
    return 1
  }
  printf '%s\n' "${newman}" > "${manifest}" || return 1
  mkdir -p "${bundle}/overlay" || return 1
  jsonf="${bundle}/overlay/svaricap-vj.json"
  printf '%s\n' "${out}" | awk -F'\t' '
    { name[NR] = $1; pre[NR] = $2; post[NR] = $3 }
    END {
      print "{"
      print "  \"schema\": \"sg13g2-vco/model-overlay/1\","
      print "  \"overlay\": \"svaricap-dsubw-vj\","
      print "  \"change\": \"dsubw vj = 0.1 -> vj = 0.3357 (nothing else)\","
      print "  \"pdk_pin\": \"IHP-Open-PDK v0.3.0 (sim/pdk.json)\","
      print "  \"upstream_issue\": \"IHP-GmbH/IHP-Open-PDK#1098\","
      print "  \"upstream_pull_request\": \"IHP-GmbH/IHP-Open-PDK#1102\","
      print "  \"upstream_merge_commit\": \"0243d867c6b7493526b141d2e4d74afa027e5b8e\","
      print "  \"files\": ["
      for (i = 1; i <= NR; i++)
        printf "    {\"name\": \"%s\", \"original_sha256\": \"%s\", \"overlaid_sha256\": \"%s\"}%s\n", name[i], pre[i], post[i], (i < NR ? "," : "")
      print "  ]"
      print "}"
    }' > "${jsonf}" || return 1
  printf '%s\t%s\t%s\t%s\n' model-overlay overlay/svaricap-vj.json "$(sha256_of "${jsonf}")" "sim/tools/svaricap_overlay.py" >> "${manifest}"
}

# write_source_provenance <sidecar> <record_id> <src_repo_rel> <sha256> <snapshot_repo_rel>
# Write the source-provenance sidecar (schema sg13g2-vco/source-provenance/1,
# documented in sim/README.md "Record currency"). Refuses to overwrite an
# existing sidecar with different content: records are append-only.
write_source_provenance() {
  local sidecar="$1" id="$2" src="$3" sha="$4" snap="$5" body
  body="$(printf '{\n  "schema": "sg13g2-vco/source-provenance/1",\n  "record_id": "%s",\n  "design_netlist_path": "%s",\n  "design_netlist_sha256": "%s",\n  "source_snapshot": "%s"\n}\n' \
    "${id}" "${src}" "${sha}" "${snap}")"
  mkdir -p "$(dirname "${sidecar}")" || return 1
  if [ -e "${sidecar}" ]; then
    [ "$(cat "${sidecar}")" = "${body}" ] && return 0
    echo "error: ${sidecar} already exists with different content (append-only)" >&2
    return 1
  fi
  printf '%s\n' "${body}" > "${sidecar}"
}

# meas_value <log> <name>
# Pull a scalar out of an ngspice batch log. `meas` prints
#   "<name>                =  <value>"
# on success and "meas ... failed!" on a miss; a miss must come back empty so
# the caller can record it as "none" instead of as a number.
meas_value() {
  local log="$1" name="$2"
  awk -v n="${name}" '$1 == n && $2 == "=" { print $3; found=1 } END { if (!found) print "" }' "${log}" | head -1
}

# detect_ngspice_version
# Print the installed ngspice's version string (e.g. "ngspice-42"), parsed
# from `ngspice --version`, or "unknown" if it could not be parsed. Requires
# ngspice on PATH -- callers already check that before sourcing this file.
detect_ngspice_version() {
  local v
  v="$(ngspice --version 2>&1 | sed -n 's/^\*\* \(ngspice-[0-9.]*\).*/\1/p' | head -1)"
  echo "${v:-unknown}"
}

# NGSPICE_MODEL_ERROR_PATTERN
# The one regex (grep -E, matched case-insensitively by ngspice_model_error /
# ngspice_model_error_lines below) that answers "did ngspice fail to resolve
# a device model or subcircuit in this log". ngspice keeps going after an
# unresolvable device and can still exit 0, so every sim/*/run_*.sh bench
# that invokes ngspice has to grep its own log for this instead of trusting
# the exit status alone -- this variable and the two functions below are the
# ONE place that does it (issue #55: six call sites had independently grown
# FOUR different pattern lists, each missing at least one string another one
# caught). Exposed as a readonly variable, not hidden inside the functions,
# so design/run_elaborate.sh -- which needs the pattern once to count matches
# and again to print the offending lines -- states it once, not twice.
#
# Each alternative below is a distinct wording ngspice actually emits for
# this failure class; extend this ONE list the next time a bench needs
# another, rather than forking a fifth private copy:
#   * "unknown subckt"                     -- an X-instance's subcircuit/model
#     card was never defined at all (e.g. a missing inductor-model .include).
#   * "could not find"                     -- covers ngspice's longer
#     "...could not find a valid modelname..." wording (a device references a
#     model name ngspice never saw defined), and any shorter form of it.
#   * "can't find"                         -- ngspice's alternate wording for
#     the same "no such model/subckt" condition on some code paths.
#   * "Unable to find definition of model" -- a Verilog-A/OSDI compact model
#     (sg13_hv_svaricap here) failed to load, so its .model reference
#     resolves to nothing.
#   * "no such device or model name"       -- another distinct ngspice
#     wording for an unresolved device/model reference (seen at the
#     design/vco.spice elaboration site).
#   * "no such (parameter|model)"          -- ngspice's ".param" / model
#     lookup failure wording.
#   * "undefined parameter"                -- a testbench .param reference
#     ngspice never saw defined; the inductor-model check has always folded
#     this into the same "netlist did not elaborate cleanly" class.
readonly NGSPICE_MODEL_ERROR_PATTERN="unknown subckt|could not find|can't find|Unable to find definition of model|no such device or model name|no such (parameter|model)|undefined parameter"

# ngspice_model_error <log>
# Return 0 (true, in the shell sense) if <log> contains any
# NGSPICE_MODEL_ERROR_PATTERN alternative, 1 (false) otherwise. Matches
# case-insensitively, like every site this replaces.
ngspice_model_error() {
  grep -qiE "${NGSPICE_MODEL_ERROR_PATTERN}" "$1"
}

# ngspice_model_error_lines <log>
# Print the matching lines from <log> (with line numbers, case-insensitive),
# for a caller that wants to show the offending text after
# ngspice_model_error already reported one -- e.g. design/run_elaborate.sh,
# which counts matches first and only prints them if the count is nonzero.
ngspice_model_error_lines() {
  grep -niE "${NGSPICE_MODEL_ERROR_PATTERN}" "$1"
}

# mint_record_id <repo_root>
# Print a candidate RECORD_ID: <UTC timestamp>-<short git SHA>-<suffix>
# (<git SHA> is "nogit" outside a git checkout; <suffix> is 8 random hex
# digits). This only PROPOSES an id -- it reserves nothing, so two callers can
# get the same one. Runners must use reserve_record_id below.
# Test hooks (frozen values): SIM_RECORD_TS, SIM_RECORD_SHA, and
# SIM_RECORD_SUFFIX (honoured by reserve_record_id's first attempt only).
mint_record_id() {
  local repo_root="$1"
  local git_sha ts suffix
  git_sha="${SIM_RECORD_SHA:-$(git -C "${repo_root}" rev-parse --short HEAD 2>/dev/null || echo nogit)}"
  ts="${SIM_RECORD_TS:-$(date -u +%Y%m%d-%H%M%S)}"
  suffix="${_RECORD_SUFFIX_OVERRIDE:-$(printf '%04x%04x' "${RANDOM}" "${RANDOM}")}"
  echo "${ts}-${git_sha}-${suffix}"
}

# reserve_record_id <repo_root> <experiment_dir>
# Mint a RECORD_ID and atomically reserve it: first an O_EXCL lock file
# (<experiment_dir>/corners/.<id>.lock, via noclobber) decides the single
# owner, then an exclusive (non-`-p`) mkdir of <experiment_dir>/corners/<id>,
# which every runner uses as its raw-log namespace. An id is also rejected
# (never reused) if any historical flat record (records/<id>*) or snapshot dir
# (netlist-snapshots/<id>) already exists. On a collision a fresh id is minted and retried (up to 50 times),
# then the call fails with a message on stderr and status 1. Prints the
# reserved id on stdout. Nothing is ever deleted: a rejected reservation dir
# we created stays behind (empty) rather than being recycled. Callers must
# open no output before this returns success.
# Diagnostic hook: when SIM_RECORD_TRACE names a file, every attempt appends one
# line "pid=<pid> attempt=<n> id=<id> mkdir=<ok|exists> bash=<version>" to it
# (single O_APPEND write, so concurrent callers do not interleave). Off by
# default; used by sim/tests/test-reserve-record-id.sh to explain a failure.
reserve_record_id() {
  local repo_root="$1" exp_dir="$2"
  local attempt=0 id
  _RECORD_SUFFIX_OVERRIDE="${SIM_RECORD_SUFFIX:-}"
  mkdir -p "${exp_dir}/corners" || { echo "reserve_record_id: cannot create ${exp_dir}/corners" >&2; return 1; }
  while [ "${attempt}" -lt 50 ]; do
    attempt=$((attempt + 1))
    id="$(mint_record_id "${repo_root}")"
    _RECORD_SUFFIX_OVERRIDE=""
    # Ownership is decided by an O_EXCL create (bash noclobber), which does not
    # depend on the installed mkdir (uutils mkdir has been seen to succeed for
    # several concurrent callers). Only the lock winner goes on to mkdir; locks
    # are never deleted (dot-name, gitignored), so a stale one forces a new id.
    if ( set -C; : > "${exp_dir}/corners/.${id}.lock" ) 2>/dev/null \
       && mkdir "${exp_dir}/corners/${id}" 2>/dev/null; then
      [ -z "${SIM_RECORD_TRACE:-}" ] || printf 'pid=%s attempt=%s id=%s mkdir=ok bash=%s\n' "${BASHPID:-$$}" "${attempt}" "${id}" "${BASH_VERSION}" >> "${SIM_RECORD_TRACE}"
      if [ -e "${exp_dir}/netlist-snapshots/${id}" ] || compgen -G "${exp_dir}/records/${id}*" >/dev/null; then
        continue   # historical evidence already uses this id; keep it, try again
      fi
      echo "${id}"
      return 0
    fi
    [ -z "${SIM_RECORD_TRACE:-}" ] || printf 'pid=%s attempt=%s id=%s mkdir=exists bash=%s\n' "${BASHPID:-$$}" "${attempt}" "${id}" "${BASH_VERSION}" >> "${SIM_RECORD_TRACE}"
  done
  echo "reserve_record_id: could not reserve a unique record id under ${exp_dir} after 50 attempts" >&2
  return 1
}

# make_scratch_workdir <mktemp-prefix>
# Create a scratch directory under ${TMPDIR:-/tmp} for ngspice to run in, copy
# this experiment's .spiceinit into it (so a cold-start run does not depend on
# whether the PDK's install.py ever symlinked one into $HOME), and arrange for
# it to be removed on exit. Sets the global WORKDIR variable and installs an
# EXIT trap that removes it.
#
# Requires the caller to have already set EXPERIMENT_DIR (every sim/*/run_*.sh
# script does this before sourcing lib.sh) and to have a "${EXPERIMENT_DIR}/.spiceinit"
# present.
make_scratch_workdir() {
  local prefix="$1"
  WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/${prefix}.XXXXXX")"
  cleanup() { rm -rf "${WORKDIR}"; }
  trap cleanup EXIT
  cp "${EXPERIMENT_DIR}/.spiceinit" "${WORKDIR}/.spiceinit"
}

# ref_network_section <section> <scratch_dir>
# Print the path of a scratch file holding one section (cards|lets|meas) of
# sim/testbench-common/ref-network.inc -- the shared ideal-RLC reference
# network the testbench templates expand. sed's `r` command can only append a
# WHOLE file, and the three sections land in three different netlist regions
# (pre-.control device cards, in-.control lets, in-.control meas), so each
# run script materializes the sections it needs into its scratch WORKDIR
# once per run (the files ride make_scratch_workdir's EXIT-trap cleanup) and
# points the `r` command at the scratch copies. Returns non-zero if the
# section is absent or empty, so a renamed marker fails the run loudly
# instead of silently expanding to nothing. No PDK dependency: the fragment
# is located relative to this file, not to any PDK install.
ref_network_section() {
  local section="$1" scratch_dir="$2"
  local frag out
  frag="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/testbench-common/ref-network.inc"
  out="${scratch_dir}/ref-network-${section}.inc"
  awk -v m="* @@ref-network:${section}@@" '
    $0 == m { on = 1; next }
    on && /^\* @@ref-network:/ { exit }
    on { print }
  ' "${frag}" > "${out}"
  if [[ ! -s "${out}" ]]; then
    echo "ref_network_section: section '${section}' not found (or empty) in ${frag}" >&2
    return 1
  fi
  echo "${out}"
}

# method_check_point <label> <temp> <axis_val> <log> <netlist> <method_csv> <tol_pct>
# Known-answer check on the extraction arithmetic itself, not on any device
# under test: pulls l_ref_1g/q_ref_1g/srf_ref out of <log> (a testbench's
# .meas outputs for the ideal reference network) and compares each against
# that network's closed form at w = 2*pi*1 GHz. The reference network is
# corner- and temperature-independent, so a healthy network's closed forms
# are constants; it is re-checked at every corner anyway, because the whole
# point is to catch a run whose extraction arithmetic silently went wrong.
#
# SINGLE SOURCE (issue #66): the closed form's R/L/C are not restated here.
# They are parsed out of <netlist>'s own Lref/Rref/Cref device cards -- the
# cards sim/testbench-common/ref-network.inc expands into every testbench --
# and decoded (ngspice scaled suffixes: 2, 1n, 100f, 1.2meg, ...) inside the
# awk below. Editing the fragment therefore re-derives every corner's check
# automatically, and a netlist whose reference network is missing or
# malformed fails every row loudly rather than silently comparing a correct
# simulation against the closed form of values it no longer contains.
# Appends one row per quantity (leff_1ghz_h, q_1ghz, srf_hz) to <method_csv>,
# in the shared
# "label,temp,axis_val,quantity,simulated,closed_form,rel_err_pct,tol_pct,status"
# format. Prints "PASS" on stdout if every quantity was within <tol_pct> of
# its closed form, "FAIL" otherwise -- deliberately a print, not a mutated
# global counter, so the caller decides what a FAIL means for its own
# pass/fail bookkeeping (see sim/tank-characterization/run_pvt_sweep.sh and
# sim/varactor-characterization/run_varactor_sweep.sh for the two different
# ways that turns out to matter).
method_check_point() {
  local label="$1" temp="$2" axis_val="$3" log="$4" netlist="$5" method_csv="$6" tol_pct="$7"
  local l_sim q_sim s_sim point_ok ref_r ref_l ref_c ref_rlc
  l_sim="$(meas_value "${log}" "l_ref_1g")"
  q_sim="$(meas_value "${log}" "q_ref_1g")"
  s_sim="$(meas_value "${log}" "srf_ref")"
  point_ok=1
  # The guard: derive the closed form's R/L/C from the netlist actually
  # simulated. An empty field means that card is absent or malformed, which
  # fails every row loudly below.
  ref_rlc="$(awk '
    /^Lref ref refn / { l = $4 }
    /^Rref refn 0 /   { r = $4 }
    /^Cref ref 0 /    { c = $4 }
    END { print r, l, c }
  ' "${netlist}")"
  read -r ref_r ref_l ref_c <<EOF
${ref_rlc}
EOF
  if [[ -z "${ref_r}" || -z "${ref_l}" || -z "${ref_c}" ]]; then
    echo "method_check_point: no reference network (Lref/Rref/Cref cards) found in ${netlist} -- expected the ref-network.inc expansion; failing every row" >&2
    ref_r=""; ref_l=""; ref_c=""
  fi
  while read -r qty sim ref err st; do
    echo "${label},${temp},${axis_val},${qty},${sim},${ref},${err},${tol_pct},${st}" >> "${method_csv}"
    if [[ "${st}" != "PASS" ]]; then point_ok=0; fi
  done < <(awk -v ls="${l_sim:-nan}" -v qs="${q_sim:-nan}" -v ss="${s_sim:-nan}" -v tol="${tol_pct}" -v RRAW="${ref_r}" -v LRAW="${ref_l}" -v CRAW="${ref_c}" '
    function val(s,  n, u) {
      # Decode an ngspice scaled number ("2", "1n", "100f", "1.2meg").
      # Anything else is a broken reference card: return "" so the whole
      # point fails loudly instead of comparing against a coerced zero.
      if (s !~ /^[0-9.+-]+(meg|[TtGgKkMmUuNnPpFfAa])?$/) return ""
      n = s + 0
      u = tolower(s); gsub(/[0-9.+-]/, "", u)
      if (u == "")  return n
      if (u == "t")   return n * 1e12
      if (u == "g")   return n * 1e9
      if (u == "meg") return n * 1e6
      if (u == "k")   return n * 1e3
      if (u == "m")   return n * 1e-3
      if (u == "u")   return n * 1e-6
      if (u == "n")   return n * 1e-9
      if (u == "p")   return n * 1e-12
      if (u == "f")   return n * 1e-15
      if (u == "a")   return n * 1e-18
      return ""
    }
    BEGIN {
      PI = 4*atan2(1,1)
      R = val(RRAW); L = val(LRAW); C = val(CRAW)
      # w pairs with the meas cards AT=1e9 (l_ref_1g names it too): the
      # 1 GHz scalar-extraction frequency, not a network property.
      w = 2*PI*1e9
      if (R != "" && L != "" && C != "") {
        # Z(w) = (R + jwL) / ((1 - w^2 LC) + jwRC)
        nr = R;  ni = w*L;
        dr = 1 - w*w*L*C;  di = w*R*C;
        den = dr*dr + di*di;
        zr = (nr*dr + ni*di)/den;
        zi = (ni*dr - nr*di)/den;
        l_ref = zi/w;
        q_ref = zi/zr;
        srf_ref = sqrt((L - R*R*C)/(L*L*C))/(2*PI);
      } else {
        l_ref = "nan"; q_ref = "nan"; srf_ref = "nan"
      }
      split("leff_1ghz_h q_1ghz srf_hz", names, " ");
      sims[1] = ls; sims[2] = qs; sims[3] = ss;
      refs[1] = l_ref; refs[2] = q_ref; refs[3] = srf_ref;
      for (i = 1; i <= 3; i++) {
        if (sims[i] == "nan" || sims[i] == "" || refs[i] == "nan") { printf "%s nan nan nan FAIL\n", names[i]; continue }
        e = (sims[i] - refs[i]) / refs[i] * 100.0;
        ae = (e < 0) ? -e : e;
        printf "%s %.6e %.6e %+.5f %s\n", names[i], sims[i], refs[i], e, (ae <= tol ? "PASS" : "FAIL");
      }
    }')
  if [[ ${point_ok} -eq 1 ]]; then echo PASS; else echo FAIL; fi
}

# ---------------------------------------------------------------------------
# Oscillator transient extractors (sim/oscillator-core/, issue #47)
# ---------------------------------------------------------------------------
#
# ngspice ships no PSS/pnoise, so every oscillator number in this repo comes
# out of a TRANSIENT plus period counting. The two functions below are that
# estimator, factored here rather than into the experiment because
# sim/oscillator-core/ has two entry points that must share one extractor:
# the graded PVT sweep, and the known-answer check that validates the
# extractor against synthetic waveforms whose frequency and settling time are
# known in closed form (run_method_check.sh). A private copy in the sweep
# script would be a copy the method check does not actually check -- see
# issue #16 for the duplication lib.sh exists to prevent.
#
# Both read an ngspice `wrdata` two-column file ("<time> <value>", whitespace
# separated) and both work on a caller-chosen measurement window, so the
# startup ramp can be excluded from a settled-oscillation measurement.

# osc_metrics <datafile> <t_start_s> [t_end_s]
# Crossing-counted frequency and amplitude of a (possibly DC-offset)
# oscillation, over the window t_start <= t <= t_end (t_end omitted or <= 0
# means "to the end of the run"). Prints ONE space-separated line:
#
#   f_hz vpp_v cycles mean_v tx_first_s tx_last_s dt_max_s n_samples
#
# Method, stated because the number is only a result with its method
# (CLAUDE.md):
#   * mean_v is the TRAPEZOIDAL time average over the window, not the
#     arithmetic mean of the samples -- ngspice's timestep is adaptive, so a
#     sample mean silently weights the densely-stepped parts of a cycle more
#     heavily. Row 8's average supply current leans on this directly.
#   * crossings are counted RISING through mean_v, not through zero: the
#     common-mode, tail and supply-current traces all ride on a DC level, and
#     counting about zero there counts nothing at all.
#   * each crossing time is LINEARLY INTERPOLATED between the two bracketing
#     samples, so the resolution floor is set by the interpolation error, not
#     by the integer crossing count. f = (nx-1) / (tx_last - tx_first) uses
#     only the first and last crossing, so per-cycle jitter averages out over
#     the window.
#   * dt_max_s is the largest sample spacing inside the window: the caller
#     needs it to state the quantization floor (a conservative bound on the
#     interpolated estimate is dt_max * f / cycles; the no-interpolation
#     bound is 1/cycles).
#
# Fewer than 3 samples, or fewer than 3 crossings, is reported as f_hz = 0
# with the amplitude still filled in -- "it did not oscillate" is a result,
# not an error (sim/README.md rule 4), and the caller decides what it means.
osc_metrics() {
  awk -v ts="${2:-0}" -v te="${3:-0}" '
    NF >= 2 {
      t = $1 + 0; v = $2 + 0
      if (t < ts) next
      if (te > 0 && t > te) next
      n++; tt[n] = t; vv[n] = v
    }
    END {
      if (n < 3) { print "0 0 0 0 0 0 0 " n+0; exit }
      lo = vv[1]; hi = vv[1]; area = 0; dtmax = 0
      for (i = 1; i <= n; i++) {
        if (vv[i] < lo) lo = vv[i]
        if (vv[i] > hi) hi = vv[i]
        if (i < n) {
          dt = tt[i+1] - tt[i]
          if (dt > dtmax) dtmax = dt
          area += 0.5 * (vv[i] + vv[i+1]) * dt
        }
      }
      span = tt[n] - tt[1]
      av = (span > 0) ? area / span : vv[1]
      vpp = hi - lo
      nx = 0
      for (i = 1; i < n; i++) {
        a = vv[i] - av; b = vv[i+1] - av
        if (a < 0 && b >= 0) {
          nx++
          x[nx] = tt[i] + (tt[i+1] - tt[i]) * (-a) / (b - a)
        }
      }
      if (nx < 3) { printf "0 %.6e 0 %.6e 0 0 %.6e %d\n", vpp, av, dtmax, n; exit }
      T = (x[nx] - x[1]) / (nx - 1)
      printf "%.6e %.6e %d %.6e %.6e %.6e %.6e %d\n", \
             1.0 / T, vpp, nx - 1, av, x[1], x[nx], dtmax, n
    }' "$1"
}

# osc_trace_extrema <datafile> <t_start_s> [t_end_s]
# The SAMPLED instantaneous minimum and maximum of a trace over the window
# t_start <= t <= t_end (t_end omitted or <= 0 means "to the end of the run"),
# and when each occurs. Prints ONE space-separated line:
#
#   vmin_v t_at_vmin_s vmax_v t_at_vmax_s dt_max_s n_samples
#
# Added for the ratified row-7 HBT compliance inequality (DR-004 (e), issue
# #112), which needs the cycle MINIMUM of V(TAIL), not its DC operating point
# or its time average -- DR-004 names both of those as stand-ins.
#
# Method and its limit, stated: the value is the extreme SAMPLE, never an
# interpolated or fitted peak. ngspice's adaptive timestep can step over the
# true extremum, so a sampled minimum is >= the true minimum and a sampled
# maximum is <= the true maximum. For a waveform that is locally sinusoidal at
# frequency f with half peak-to-peak A near the extremum, the shortfall is at
# most A * (1 - cos(pi * f * dt_max)) (the true extremum lies within dt_max/2
# of a sample); the caller owns that bound because only it knows f and A.
# dt_max_s is the largest sample spacing in the window -- conservative against
# the local spacing at the extremum. A sharper-than-sinusoidal extremum (a
# cusp) can hide more than this bound; that is a stated limit, not a guarantee.
#
# Fewer than 1 sample in the window prints "nan nan nan nan nan 0".
osc_trace_extrema() {
  awk -v ts="${2:-0}" -v te="${3:-0}" '
    NF >= 2 {
      t = $1 + 0; v = $2 + 0
      if (t < ts) next
      if (te > 0 && t > te) next
      n++
      if (n == 1 || v < lo) { lo = v; tlo = t }
      if (n == 1 || v > hi) { hi = v; thi = t }
      if (n > 1 && t - pt > dtmax) dtmax = t - pt
      pt = t
    }
    END {
      if (n < 1) { print "nan nan nan nan nan 0"; exit }
      printf "%.9e %.6e %.9e %.6e %.6e %d\n", lo, tlo, hi, thi, dtmax + 0, n
    }' "$1"
}

# osc_settle <datafile> <frac> <t_final_start_s>
# Startup settling time: when the oscillation envelope first reaches <frac>
# of its FINAL peak-to-peak amplitude and stays there. Prints ONE line:
#
#   t_settle_s vpp_final_v n_extrema
#
# Method: vpp_final is the peak-to-peak over [t_final_start, end of run] --
# the window the caller has already decided is settled. The envelope is then
# taken from successive local extrema of the trace (sign changes of the
# first difference), with extrema closer than 2 % of vpp_final to the
# previous kept extremum discarded so numerical ripple on a stiff solution
# does not register as a cycle. t_settle is the time of the earliest extremum
# from which EVERY later half-cycle swing is >= frac * vpp_final, i.e. the
# envelope's last crossing of that level, not its first -- a ringing or
# beating envelope must not be reported as settled at its first excursion.
# "nan" means the envelope never reached the level and stayed: a non-starting
# or still-ramping corner, which is a finding to record, not an error.
osc_settle() {
  awk -v frac="${2:-0.9}" -v tfs="${3:-0}" '
    NF >= 2 { n++; tt[n] = $1 + 0; vv[n] = $2 + 0 }
    END {
      if (n < 5) { print "nan 0 0"; exit }
      lo = ""; hi = ""
      for (i = 1; i <= n; i++) {
        if (tt[i] < tfs) continue
        if (lo == "" || vv[i] < lo) lo = vv[i]
        if (hi == "" || vv[i] > hi) hi = vv[i]
      }
      if (lo == "") { print "nan 0 0"; exit }
      vppf = hi - lo
      if (vppf <= 0) { printf "nan %.6e 0\n", vppf; exit }
      # local extrema of the whole trace, ripple-filtered
      m = 0
      for (i = 2; i < n; i++) {
        d0 = vv[i] - vv[i-1]; d1 = vv[i+1] - vv[i]
        if (d0 == 0 && d1 == 0) continue
        if ((d0 >= 0 && d1 < 0) || (d0 <= 0 && d1 > 0)) {
          if (m > 0) {
            dv = vv[i] - ev[m]; if (dv < 0) dv = -dv
            if (dv < 0.02 * vppf) continue
          }
          m++; et[m] = tt[i]; ev[m] = vv[i]
        }
      }
      if (m < 3) { printf "nan %.6e %d\n", vppf, m; exit }
      # last index from which every later half-cycle swing clears the level
      lim = frac * vppf
      idx = 0
      for (k = m - 1; k >= 1; k--) {
        sw = ev[k+1] - ev[k]; if (sw < 0) sw = -sw
        if (sw < lim) { idx = k + 1; break }
      }
      if (idx == 0) { printf "%.6e %.6e %d\n", et[1], vppf, m; exit }
      if (idx > m - 1) { printf "nan %.6e %d\n", vppf, m; exit }
      printf "%.6e %.6e %d\n", et[idx], vppf, m
    }' "$1"
}

# ---------------------------------------------------------------------------
# Phase-noise / ISF extractors (sim/phase-noise/, issue #49)
# ---------------------------------------------------------------------------
#
# These implement the ONE estimator sim/phase-noise/ grades row 4 through: an
# impulse-response measurement of the oscillator's impulse sensitivity function
# (ISF), in its UNNORMALIZED form
#
#     Gq(phi) = d(phi_excess) / d(q_injected)          [rad / coulomb]
#
# so that the Hajimiri-Lee kernel can be evaluated WITHOUT ever measuring
# q_max = C_node * V_swing separately (Gq = Gamma / q_max identically, and
# q_max cancels out of the phase-noise expression -- see pn_l_dbc below). That
# is not a cosmetic choice: q_max on a tank loaded by 32 varactor instances,
# two EM-fitted inductor ladders and a MIM is not a quantity this repo can
# measure without introducing an error bar larger than the one the ISF itself
# carries.
#
# They live HERE and not in sim/phase-noise/pn_bench.sh for the same reason
# osc_metrics/osc_settle do: sim/phase-noise/run_method_check.sh has to
# validate the SAME functions the measured run grades with, against synthetic
# oscillators whose ISF and phase noise are known in closed form, and it must
# do so with no PDK install. A private copy inside the experiment would be a
# copy the method check does not check (issue #16).
#
# Bash-3.2 / POSIX-awk clean, like the rest of this file.

# pn_window_mean <datafile> <t_start_s> <t_end_s>
# Trapezoidal time average of a wrdata two-column trace over the window
# (t_end <= 0 means "to the end of the run"). Printed separately from
# osc_metrics because the ISF bench must apply the SAME crossing threshold to
# the reference and the perturbed run: letting each run compute its own mean
# would fold any DC shift the perturbation caused into the measured crossing
# times, which is exactly the quantity being measured.
pn_window_mean() {
  awk -v ts="${2:-0}" -v te="${3:-0}" '
    NF >= 2 {
      t = $1 + 0; v = $2 + 0
      if (t < ts) next
      if (te > 0 && t > te) next
      n++
      if (n > 1) { area += 0.5 * (pv + v) * (t - pt) }
      else { t0 = t }
      pt = t; pv = v
    }
    END {
      if (n < 2) { print "nan"; exit }
      span = pt - t0
      printf "%.10e\n", (span > 0) ? area / span : pv
    }' "$1"
}

# pn_crossings <datafile> <t_start_s> <t_end_s> <threshold_v>
# Print the LINEARLY INTERPOLATED time of every rising crossing of <threshold_v>
# inside the window, one per line, in increasing time order.
#
# Same interpolated-rising-crossing estimator osc_metrics() counts frequency
# with -- deliberately, so the phase-noise bench and the frequency bench share
# one validated notion of "when did this oscillation cross" -- but emitting the
# crossing TIMES rather than a frequency, because the ISF measurement is a
# comparison of two runs' crossing times, not of their frequencies.
#
# The threshold is an ARGUMENT, not a per-run mean: see pn_window_mean.
pn_crossings() {
  awk -v ts="${2:-0}" -v te="${3:-0}" -v thr="${4:-0}" '
    NF >= 2 {
      t = $1 + 0; v = $2 + 0
      if (t < ts) { pt = t; pv = v; have = 1; next }
      if (te > 0 && t > te) next
      if (have) {
        a = pv - thr; b = v - thr
        if (a < 0 && b >= 0) printf "%.12e\n", pt + (t - pt) * (-a) / (b - a)
      }
      pt = t; pv = v; have = 1
    }' "$1"
}

# pn_isf_steps <ref_crossfile> <pert_crossfile> <imp_times_csv> <plateau_frac> <t_end_s>
# The core of the ISF measurement. Given the crossing times of a REFERENCE run
# and of a run identical to it except for a train of charge impulses at the
# times in <imp_times_csv>, recover the permanent excess-phase STEP each
# impulse produced, and the phase of the carrier at which it landed.
#
# Method, stated because the number is only a result with its method
# (CLAUDE.md):
#   * crossings are matched between the two runs by NEAREST TIME, not by index:
#     a phase step large enough to move a crossing across a window boundary
#     would silently misalign an index match. A match further than a quarter
#     period away is counted in the GUARD line rather than used.
#   * tau_n = t_pert,n - t_ref,n is the crossing-time offset. An impulse
#     produces a permanent step in tau and, after the amplitude transient has
#     died, nothing else -- so tau(t) is a STAIRCASE. That is not assumed: the
#     per-plateau spread is reported (`ripple`), and the flatness of the
#     pre-first-impulse baseline is reported as the method's own null floor.
#   * a plateau is measured over only the LAST <plateau_frac> of each
#     inter-impulse interval, so the amplitude transient the impulse also
#     excited is excluded by construction rather than assumed to be absent.
#   * excess phase is dphi = -2*pi*(tau_after - tau_before)/T. The sign is the
#     physical one: a later crossing is a phase LAG. T is the mean period of
#     the perturbed run over the whole window.
#   * the phase at which impulse k landed is measured from the PERTURBED run's
#     own crossings (phi = 2*pi*(t_imp - t_cross)/(t_next - t_cross)), so the
#     cumulative phase the earlier impulses already imposed cannot bias the
#     phase axis. phi = 0 is a rising crossing of the threshold.
#
# Prints, in this order:
#   GUARD <n_ref> <n_pert> <n_matched> <n_far> <period_s>
#   BASE  <tau_mean_s> <tau_rms_s> <n_samples>
#   IMP <k> <t_imp_s> <phi_rad> <tau_before_s> <tau_after_s> <dtau_s> <dphi_rad> <ripple_after_s> <n_after>
# one IMP line per impulse.
pn_isf_steps() {
  local ref="$1" pert="$2" imps="$3" pfrac="${4:-0.4}" tend="$5"
  awk -v imps="${imps}" -v pfrac="${pfrac}" -v tend="${tend}" '
    BEGIN { PI = 4*atan2(1,1) }
    FNR == NR { nr++; tr[nr] = $1 + 0; next }
    { np++; tp[np] = $1 + 0 }
    END {
      if (nr < 4 || np < 4) { print "GUARD " nr+0 " " np+0 " 0 0 nan"; exit }
      period = (tp[np] - tp[1]) / (np - 1)
      nfar = 0; nm = 0
      for (i = 1; i <= nr; i++) {
        best = -1; bd = 1e30
        for (j = 1; j <= np; j++) {
          d = tp[j] - tr[i]; if (d < 0) d = -d
          if (d < bd) { bd = d; best = j }
        }
        if (bd > 0.25 * period) { nfar++; continue }
        nm++; mt[nm] = tr[i]; mtau[nm] = tp[best] - tr[i]
      }
      printf "GUARD %d %d %d %d %.10e\n", nr, np, nm, nfar, period
      m = split(imps, ti, ",")
      # ---- baseline: everything before the first impulse
      s = 0; s2 = 0; nb = 0
      for (i = 1; i <= nm; i++) if (mt[i] < ti[1]) { nb++; s += mtau[i]; s2 += mtau[i]*mtau[i] }
      bmean = (nb > 0) ? s / nb : 0
      brms = (nb > 1) ? sqrt((s2 - nb*bmean*bmean) / (nb - 1)) : 0
      printf "BASE %.10e %.10e %d\n", bmean, brms, nb
      prev = bmean
      for (k = 1; k <= m; k++) {
        hi  = (k < m) ? ti[k+1] : tend + 0
        dtk = hi - ti[k]
        lo  = hi - pfrac * dtk
        s = 0; s2 = 0; n = 0
        for (i = 1; i <= nm; i++) if (mt[i] >= lo && mt[i] < hi) { n++; s += mtau[i]; s2 += mtau[i]*mtau[i] }
        if (n == 0) { printf "IMP %d %.10e nan nan nan nan nan nan 0\n", k, ti[k]; continue }
        cur  = s / n
        ripp = (n > 1) ? sqrt((s2 - n*cur*cur) / (n - 1)) : 0
        # phase of the carrier at the impulse, from the perturbed run itself
        phi = -1
        for (j = 1; j < np; j++) if (tp[j] <= ti[k] && tp[j+1] > ti[k]) {
          phi = 2*PI * (ti[k] - tp[j]) / (tp[j+1] - tp[j]); break
        }
        dtau = cur - prev
        dphi = -2*PI * dtau / period
        if (phi < 0) printf "IMP %d %.10e nan %.10e %.10e %.10e %.10e %.10e %d\n", \
                            k, ti[k], prev, cur, dtau, dphi, ripp, n
        else          printf "IMP %d %.10e %.8f %.10e %.10e %.10e %.10e %.10e %d\n", \
                            k, ti[k], phi, prev, cur, dtau, dphi, ripp, n
        prev = cur
      }
    }' "${ref}" "${pert}"
}

# PN_AWK_FINITE: awk function source, prepended to phase-noise awk programs.
# pn_fin(s) is 1 only for a well-formed decimal number whose value is finite.
# It rejects nan/NaN/inf/-inf in any case, empty and malformed strings, and
# literals that overflow to infinity -- awk's own "+ 0" conversion accepts or
# silently zeroes several of those (issue #137).
PN_AWK_FINITE='function pn_fin(s,   v) {
  if (s !~ /^[-+]?([0-9]+[.]?[0-9]*|[.][0-9]+)([eE][-+]?[0-9]+)?$/) return 0
  v = s + 0
  return (v <= 1.7976931348623157e308 && v >= -1.7976931348623157e308)
}'

# pn_is_finite <string>: exit 0 iff the argument is a finite decimal number.
pn_is_finite() {
  awk -v s="${1-}" "${PN_AWK_FINITE}"' BEGIN { exit pn_fin(s) ? 0 : 1 }'
}

# pn_gamma_stats <phi_gamma_file>
# Reduce a measured ISF -- a file of "<phi_rad> <Gq_rad_per_coulomb>" lines,
# sampled at M phases over one period -- to the scalars the phase-noise kernel
# needs. Prints ONE space-separated line:
#
#   rms_trapz rms_sample c0 c1 c2 c3 max_phase_gap_rad n
#
# rms_trapz is the PRIMARY figure: Gamma_rms^2 is defined as the mean of
# Gamma^2 over the CYCLE, (1/2pi) * integral(Gamma^2 dphi), and the samples are
# not exactly equally spaced in phase (the impulse train's spacing is designed
# to walk the phase by T/M per impulse, but the oscillator's own period is only
# known to the accuracy of the run that measured it). The trapezoidal integral
# over the phase-sorted, wrapped samples is correct to O(dphi^2) at any
# spacing; the naive sample mean-square (rms_sample) is only correct for an
# exactly uniform grid, and is printed alongside so the reader can see how much
# the non-uniformity mattered.
#
# c0..c3 are the ISF's DC and first three Fourier coefficient MAGNITUDES, by
# the same quadrature. They are not used in the 1/f^2 kernel -- they are
# recorded because c0 is what converts low-frequency (1/f, and any bias-network)
# noise into close-in phase noise, and because a c3 comparable to c1 is the
# signature that M samples per period is too few (see max_phase_gap_rad).
pn_gamma_stats() {
  awk "${PN_AWK_FINITE}"'
    BEGIN { PI = 4*atan2(1,1) }
    NF == 0 { next }
    # Any line that is not exactly two finite numbers is a broken measurement:
    # reject the whole file rather than reduce the survivors (issue #137).
    NF != 2 || !pn_fin($1) || !pn_fin($2) { bad++; next }
    { n++; p[n] = $1 + 0; g[n] = $2 + 0 }
    END {
      if (bad > 0 || n < 4) { print "nan nan nan nan nan nan nan " n+0; exit }
      for (i = 1; i <= n; i++) for (j = i+1; j <= n; j++) if (p[j] < p[i]) {
        tp = p[i]; p[i] = p[j]; p[j] = tp; tg = g[i]; g[i] = g[j]; g[j] = tg
      }
      # close the cycle by wrapping the first sample round to phi+2pi
      p[n+1] = p[1] + 2*PI; g[n+1] = g[1]
      s2 = 0; ssamp = 0; maxgap = 0
      for (k = 0; k <= 3; k++) { a[k] = 0; b[k] = 0 }
      for (i = 1; i <= n; i++) {
        d = p[i+1] - p[i]
        if (d > maxgap) maxgap = d
        s2 += 0.5 * (g[i]*g[i] + g[i+1]*g[i+1]) * d
        ssamp += g[i]*g[i]
        for (k = 0; k <= 3; k++) {
          a[k] += 0.5 * (g[i]*cos(k*p[i]) + g[i+1]*cos(k*p[i+1])) * d
          b[k] += 0.5 * (g[i]*sin(k*p[i]) + g[i+1]*sin(k*p[i+1])) * d
        }
      }
      rms_t = sqrt(s2 / (2*PI))
      rms_s = sqrt(ssamp / n)
      c0 = a[0] / (2*PI); if (c0 < 0) c0 = -c0
      printf "%.8e %.8e %.8e", rms_t, rms_s, c0
      for (k = 1; k <= 3; k++) printf " %.8e", sqrt((a[k]/PI)^2 + (b[k]/PI)^2)
      printf " %.6f %d\n", maxgap, n
    }' "$1"
}

# pn_l_dbc <gamma_q_rms_rad_per_C> <s_i_a2_per_hz> <offset_hz>
# The 1/f^2-region phase-noise kernel, in dBc/Hz. Prints TWO numbers:
#
#   L_both_sidebands   L_hl_paper_form
#
# BOTH are printed, and the record states which is quoted, because the two
# differ by exactly 3 dB and the difference is a real, documented ambiguity in
# the literature rather than an arithmetic slip:
#
#   L(df) = Gq_rms^2 * S_i / (2 * (2*pi*df)^2)          <- quoted as primary
#   L(df) = Gq_rms^2 * S_i / (4 * (2*pi*df)^2)          <- Hajimiri-Lee 1998
#                                                          eq. 14 as literally
#                                                          written
#
# The first is what the cyclostationary derivation gives when noise at BOTH
# ω0+Δω and ω0-Δω is counted (they fold to the same offset and are
# independent, so their powers add); the HL paper's worked substitution counts
# only the upper sideband. The first also reproduces Leeson's linear-tank
# kernel EXACTLY for an ideal LC (Gamma = cos, Gq_rms = 1/(sqrt2 * C * A),
# S_i = 4kTG): both reduce to kTG/(C^2 A^2 dw^2). sim/phase-noise's method
# check verifies that identity numerically, which is why the both-sideband
# form -- the more pessimistic of the two -- is the one this repo quotes.
#
# S_i is the ONE-SIDED equivalent noise-current PSD at the injection port,
# A^2/Hz (i.e. the square of ngspice's `inoise_spectrum`, which is A/sqrt(Hz)).
pn_l_dbc() {
  awk -v g="$1" -v si="$2" -v df="$3" 'BEGIN {
    PI = 4*atan2(1,1); dw = 2*PI*df
    if (g == "nan" || si == "nan" || g <= 0 || si <= 0 || dw <= 0) { print "nan nan"; exit }
    l2 = g*g*si / (2*dw*dw)
    printf "%.4f %.4f\n", 10*log(l2)/log(10), 10*log(l2/2)/log(10)
  }'
}

# pn_imp_times <t_first_s> <dt_s> <n>
# The impulse-train schedule, as a comma-separated list of centroid times.
# Shared by sim/phase-noise's method check and its measured run for the same
# reason the extractors are: the method check has to exercise the same train
# the measured run is read through, not a lookalike.
pn_imp_times() {
  awk -v t1="$1" -v dt="$2" -v n="$3" 'BEGIN {
    for (k = 0; k < n; k++) printf "%s%.12e", (k ? "," : ""), t1 + k*dt
    printf "\n"
  }'
}

# pn_pwl_train <imp_times_csv> <half_width_s> <amplitude_a>
# Render the schedule as an ngspice PWL argument list: a symmetric TRIANGLE of
# half-width hw and peak amp at each centroid, i.e. exactly q = amp*hw coulombs
# per impulse, with the centroid at the apex.
#
# A triangle rather than a rectangle because its charge and its centroid are
# both exact under trapezoidal integration once the solver takes the PWL's
# breakpoints (which it always does), so neither the injected charge nor the
# effective impulse instant depends on the timestep. Its cost is that it is not
# a delta: it attenuates the ISF's n-th harmonic by roughly (1 - (n*pi*w/T0)^2/6)
# for full width w, which is the `width` term in the method check's derived
# tolerance.
#
# An amplitude of 0 still emits every breakpoint. That is load-bearing: the
# reference run uses this same call with amp = 0 so that the reference and the
# perturbed deck have an identical timestep schedule until the first non-zero
# impulse.
pn_pwl_train() {
  awk -v imps="$1" -v hw="$2" -v amp="$3" 'BEGIN {
    n = split(imps, t, ",")
    printf "0 0"
    for (k = 1; k <= n; k++)
      printf " %.12e 0 %.12e %.10e %.12e 0", t[k]-hw, t[k], amp+0, t[k]+hw
    printf "\n"
  }'
}

# pn_inoise_table <ngspice-log>
# Print "<frequency> <inoise_spectrum>" for every row of the `print
# inoise_spectrum` table an ngspice `noise` analysis emitted into a batch log.
# ngspice prints these as "<index>\t<freq>\t<value>" under an "Index
# frequency inoise_spectrum" header; nothing else in the log has that shape.
pn_inoise_table() {
  awk '
    /^Index[ \t]+frequency[ \t]+inoise_spectrum/ { inblk = 1; next }
    inblk && /^-+$/ { next }
    inblk && NF >= 3 && $1 ~ /^[0-9]+$/ { print $2, $3; next }
    inblk && NF == 0 { next }
    inblk { inblk = 0 }
  ' "$1"
}

# pn_inoise_median
# The ONE port-noise median (issue #652): the MEDIAN of the inoise_spectrum
# samples read from stdin -- ONE current per line, A/sqrt(Hz) -- printed
# "%.8e", or "nan" when there is no sample or ANY line is not a positive
# finite number. Every line is a sample, so an empty line is a malformed
# one: a malformed/non-finite/non-positive sample poisons the whole median
# rather than being dropped from it (issue #137). Both ISF paths read their
# S_i through this function -- the local pilot and the method check through
# pn_inoise_from_log below, the fleet reducer through the port-noise CSV it
# publishes -- so a change to the arithmetic or the precision cannot move the
# reported phase noise in one path alone.
# The median rather than a single point because the band is swept deliberately
# (see tb_vco_port_noise.spice.tmpl's header): a referral that was ill
# conditioned at one frequency shows up as a spread across the band, which the
# caller records, rather than as a silently wrong scalar.
pn_inoise_median() {
  awk "${PN_AWK_FINITE}"'
    NF != 1 || !pn_fin($1) || $1 + 0 <= 0 { bad++ }
    { n++; v[n] = $1 + 0 }
    END {
      if (n == 0 || bad > 0) { print "nan"; exit }
      for (i = 1; i <= n; i++) for (j = i+1; j <= n; j++) if (v[j] < v[i]) { t=v[i]; v[i]=v[j]; v[j]=t }
      printf "%.8e\n", (n % 2) ? v[(n+1)/2] : 0.5*(v[n/2] + v[n/2+1])
    }'
}

# pn_inoise_from_rows
# The "<frequency> <inoise_spectrum>" rows pn_inoise_table prints, on stdin,
# reduced to the median current or "nan": the row half of the log adapter,
# shared by pn_inoise_from_log and by the local pilot (which keeps the rows
# it parsed once for its published port-noise CSV). A row that is not a
# frequency/current pair, or whose frequency is not a positive finite number,
# is a broken sweep: its current is handed on as non-finite, and every
# current -- well-formed or not -- is then judged by pn_inoise_median.
pn_inoise_from_rows() {
  awk "${PN_AWK_FINITE}"'{ print (NF == 2 && pn_fin($1) && $1 + 0 > 0) ? $2 : "nan" }' | pn_inoise_median
}

# pn_inoise_from_log <ngspice-log>
# pn_inoise_table's rows of <ngspice-log> through pn_inoise_from_rows: the
# median inoise_spectrum over the band, or "nan".
pn_inoise_from_log() {
  pn_inoise_table "$1" | pn_inoise_from_rows
}

# pn_reduce_ensemble <realizations.csv> <n_tank> <n_tail> <n_phases>
# Validate the pilot's realization CSV, THEN reduce the tank-port rows. Prints
# the same nine fields the driver reads:
#   gq_mean gq_sd n l1_mean l1_sd l1_min l1_max l10_mean l10_sd
# Required coverage: tank realizations 1..n_tank and tail 1..n_tail each
# present exactly once, every mandatory scalar a finite number, the ISF
# sampled at exactly n_phases phases. On any violation nothing is printed to
# stdout, one "pn_reduce_ensemble: <port> r<idx>: <reason>" line per problem
# goes to stderr, and the status is 1. A finite value that misses a target is
# NOT a violation. (issue #137)
pn_reduce_ensemble() {
  awk -F, -v ntank="$2" -v ntail="$3" -v nph="$4" "${PN_AWK_FINITE}"'
    function bad(port, idx, why) { printf "pn_reduce_ensemble: %s r%s: %s\n", port, idx, why > "/dev/stderr"; nbad++ }
    NR == 1 { next }
    {
      port = $1; idx = $2
      key = port SUBSEP idx
      if (port != "tank" && port != "tail") { bad(port, idx, "unknown port"); next }
      if (!(idx ~ /^[0-9]+$/)) { bad(port, idx, "malformed realization index"); next }
      if (key in seen) { bad(port, idx, "duplicate realization"); next }
      seen[key] = 1
      if (NF < 17) { bad(port, idx, "incomplete row (" NF " fields, need 17)"); next }
      split("dq_c f0_hz vpp_diff_v gq_rms_trapz gq_rms_sample c0 c1 c2 c3 max_phase_gap_rad", nm, " ")
      ok = 1
      for (f = 3; f <= 12; f++) if (!pn_fin($f)) { bad(port, idx, "non-finite or malformed " nm[f-2] " = \"" $f "\""); ok = 0 }
      if (!pn_fin($16)) { bad(port, idx, "non-finite or malformed l_1mhz_dbc = \"" $16 "\""); ok = 0 }
      if (!pn_fin($17)) { bad(port, idx, "non-finite or malformed l_10mhz_dbc = \"" $17 "\""); ok = 0 }
      if ($13 != nph) { bad(port, idx, "ISF sampled at " $13 " phases, need " nph); ok = 0 }
      if (ok && $6 + 0 <= 0) { bad(port, idx, "non-positive gq_rms_trapz = " $6); ok = 0 }
      if (!ok) next
      if (port == "tank") {
        n++; g += $6; g2 += $6*$6; a += $16; a2 += $16*$16; b += $17; b2 += $17*$17
        if (n == 1 || $16 + 0 < lo) lo = $16 + 0
        if (n == 1 || $16 + 0 > hi) hi = $16 + 0
      }
    }
    END {
      for (i = 1; i <= ntank; i++) if (!(("tank" SUBSEP i) in seen)) bad("tank", i, "missing realization")
      for (i = 1; i <= ntail; i++) if (!(("tail" SUBSEP i) in seen)) bad("tail", i, "missing realization")
      for (k in seen) { split(k, kk, SUBSEP); if (kk[2] + 0 > (kk[1] == "tank" ? ntank : ntail)) bad(kk[1], kk[2], "unexpected realization outside the declared ensemble") }
      if (nbad > 0) exit 1
      if (n == 0) { print "pn_reduce_ensemble: no tank realization" > "/dev/stderr"; exit 1 }
      gm = g/n; am = a/n; bm = b/n
      gs = (n > 1) ? sqrt((g2 - n*gm*gm)/(n-1)) : 0
      as = (n > 1) ? sqrt((a2 - n*am*am)/(n-1)) : 0
      bs = (n > 1) ? sqrt((b2 - n*bm*bm)/(n-1)) : 0
      printf "%.6e %.6e %d %.4f %.4f %.4f %.4f %.4f %.4f\n", gm, gs, n, am, as, lo, hi, bm, bs
    }' "$1"
}
