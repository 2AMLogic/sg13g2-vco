# shellcheck shell=bash
# Sourced helper: the tagged klayout-tools wheel the committed layout records
# reproduce under, provisioned into a throwaway venv.  The record pin
# (KLT_RECORD_PIN) and the provisioning are written once here for
# layout/drc.sh, layout/erc.sh and both klt legs of layout/lvs.sh, so the
# drivers cannot disagree on which wheel they run and a pin bump is one edit.
#
# Not the claims pin: .github/klt-version moved to 0.9.2 in #416, ahead of
# these records, which regenerate under it via #266.  Never the host's klt
# either: a post-tag git build reports another version and ships another
# curated deck.  `klayout` stays unpinned in the venv on purpose
# (klayout-tools declares klayout>=0.30, so the resolver takes the newest
# module); pinning it changes what regenerated reports record.
#
# Usage: klt_release <var> <version> [<env-dir> [<match>]]
#   Provisions klayout-tools==<version> into <env-dir> with `uv` when the venv
#   has no klt executable yet, refuses any other version, and sets <var> to
#   that executable's path.
#   <env-dir>  defaults to $KLT_RELEASE_ENV, else layout/build/klt-<version>
#              (gitignored scratch).
#   <match>    `exact` (default): `klt --version` reports "klt <version>".
#              `prefix`: "klt <version>" followed by anything, so a
#              pre-release build of that version passes (layout/lvs.sh's
#              newest-release leg).
# Prints an error and exits 1 when uv is missing and the venv has to be
# built, or when the environment holds another version.

# shellcheck disable=SC2034 # KLT_RECORD_PIN is consumed by the sourcing drivers
KLT_RECORD_PIN="0.8.0"
KLT_BUILD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/build"

klt_release() {
  [[ $# -ge 2 && $# -le 4 ]] || {
    echo "usage: klt_release <var> <version> [<env-dir> [exact|prefix]]" >&2; exit 1; }
  # Assign in a scope with no locals that could shadow the caller's variable.
  set -- "$1" "$2" "${3:-${KLT_RELEASE_ENV:-${KLT_BUILD_DIR}/klt-$2}}" "${4:-exact}"
  _klt_ensure_release "$2" "$3" "$4"
  printf -v "$1" '%s/bin/klt' "$3"
}

_klt_ensure_release() {
  local want="$1" env="$2" match="$3"
  local klt="${env}/bin/klt"
  if [[ ! -x "${klt}" ]]; then
    command -v uv >/dev/null 2>&1 || {
      echo "error: uv not on PATH, needed to provision klayout-tools==${want} into ${env}" >&2
      exit 1; }
    if [[ ! -f "${env}/pyvenv.cfg" || ! -x "${env}/bin/python" ]]; then
      uv venv -q "${env}" || exit $?
    fi
    VIRTUAL_ENV="${env}" uv pip install -q "klayout-tools==${want}" || exit $?
  fi
  local got=""
  got="$("${klt}" --version 2>&1 | head -1)" || true
  local ok=1
  if [[ "${match}" == prefix ]]; then
    [[ "${got}" == "klt ${want}"* ]] || ok=0
  else
    [[ "${got}" == "klt ${want}" ]] || ok=0
  fi
  [[ "${ok}" -eq 1 ]] || {
    echo "error: ${env} does not hold the tagged klayout-tools ${want}" \
      "(its \`klt --version\` reports '${got}')" >&2
    exit 1; }
}
