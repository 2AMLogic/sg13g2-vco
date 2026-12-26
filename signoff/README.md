# klt signoff: this block's graded T1 state

- **Status**: standing convention, established by issue #34. The verdict
  of record for this block's T1 (sim-validated) standing is the committed
  report rendered by `klt signoff --manifest` — never a hand-maintained
  checkbox list in an issue body.
- **Date**: 2026-09-21, issue #34.
- **Consumes**: `klt signoff` (klayout-tools, pinned release from
  PyPI, version in `.github/klt-version`) and the vendored checklist below.
- **Does not**: grade anything itself. Every row's verdict comes from the
  tool's own mechanical parse-and-grade; this directory only declares what
  the block is (`block`, `kind`) and where each item's evidence lives.

## What lives here

| Path | What it is |
|---|---|
| `manifest.json` | The block manifest: `block`, `kind`, and the per-item `evidence` map `klt signoff --manifest` grades. The fleet roll-up (2AMLogic/2am#956) consumes exactly this file; `sg13g2-vco` is the row identity. |
| `t1-report.json` | The **verdict of record**: the committed `klt signoff --format json` output. CI re-renders the report on every push and PR and fails on any byte-drift (`.github/scripts/check-signoff.sh`), so a manifest citation whose artifact has since changed fails rather than rotting. |
| `evidence/` | Issue #243: the audited **inventories** (`inventory-{1-design-sources,9-testbenches,10-repo-hygiene}.json`, every member file with its sha256) and the three artifact-anchored generic envelopes (`t1-item-{1,9,10}-*.json`, `"t1_item": N`, `provenance.input` bound to the inventory) that back items 1, 9 and 10. Generated, never hand-edited. |
| `_evidence.py` | Issue #334: the scaffolding both generators below speak -- the `kind: "generic"` envelope skeleton, the prefixed `sha256:<hex>` convention, the JSON spelling, the manifest `evidence` pin (re-sorted by integer item number) and the shared `--root`/`--check`/`--regen` CLI. Defined once so a `klt signoff` schema change lands in one place instead of two; each generator keeps what its artifact *is*, how `status` is derived and its summary text. Not a CLI itself. Tests: `tests/stdlib/test_signoff_evidence.py`, whose last class fails if the two generators ever stop emitting one envelope skeleton. |
| `inventories.py` | The only writer and verifier of `evidence/`. `--regen` rebuilds inventories, envelopes and the manifest pins together; `--check` (CI: `check-all.sh signoff-inventories`) re-derives them from the live tree. Stdlib only; drift tests in `tests/stdlib/test_signoff_inventories.py`. |
| `characterization.py`, `characterization-rows.json`, `characterization.md` | Issue #261, T1 item 8. `characterization.md` is the **generated** aggregated report: one line per ratified `spec/target-spec.md` row (0-11) with target, measured value, binding corner, verdict and the linked records. The generator reads only the spec table, the row map and `sim/record-currency.json`; a row grades `pass`/`fail` only from a record the index calls `current`, otherwise it is `pending` and names why (record state, or the issue owing the graded run). `--check` (CI: `check-all.sh signoff-characterization`) names the row whose line drifted. Drift tests: `tests/stdlib/test_signoff_characterization.py`. |
| `design-evidence-tiers.md` | Vendored copy of the T1-T4 evidence-tier checklist `klt signoff` parses (see provenance below). Vendored so the render is reproducible from this repo alone, at a checklist revision this repo names and hashes, rather than at whatever revision the installed wheel happens to bundle (see "Why the checklist doc is vendored"). |
| `pin-safety.md` | The audit of record and operator runbook for the hash-pinned signoff surface: the four-tier pinned-member map (inventory-pinned / generator-owned / manifest-cited / gated-elsewhere), the verified audit result, the explicit N/A findings, and the copy-exact edit path (triage regex → exact inventory-derived list → regen → verify). Read it before editing anything in tiers 1, 3 or 4. |

**Item 8 (issue #261): cited, `unmet` (`check_failed`) -- on purpose.** The
generic envelope `evidence/t1-item-8-characterization.json` is bound to
`characterization.md` and carries a *derived* `status`: `pass` only when every
graded row is `pass`. Today 0 of the 25 indexed records are `current` and the
graded runs (#50, #53) and the statistical/post-layout rows (#244, #260) are
outstanding, so 9 rows are `pending`, 3 are conditions and the status is
`fail`. That is the finding, not a defect. klt 0.7.0 accepts the envelope and
renders item 8 `unmet`. Refresh: `python3 -I signoff/characterization.py
--regen`, then re-render `t1-report.json`.

**Current state (2026-10-17, issues #242, #243): 5 of 11 T1 items `met` -- items
1 (design sources), 2 (layout), 3 (DRC), 9 (testbenches) and 10 (repo hygiene).** Every other item renders `unmet` with `reason: "no_evidence"`.
The citations, and the ones deliberately left out:

- **Item 2 (Layout): cited, `met`.** The evidence is
  `layout/drc/vco-drc-ihp.json`, the IHP-native DRC envelope, pinned to
  `layout/vco.gds`'s content hash. It renders `input_verified: true`. `klt
  signoff` grades item 2 on *any* passing native envelope and cannot check
  relevance (see the bullet below), so this envelope is the freshness anchor
  only: it goes `stale_evidence` the moment the stream changes, which was
  checked with a wrong pin. **The claim it stands for is the item's own
  bar**, "committed GDS/OASIS, reproducibly generated". The backing for that
  is `layout/PROVENANCE.md` §2 (scripted, headless, byte-identical cold
  builds) and the cross-host cold regeneration re-run for #62, which was
  byte-identical (`layout/PROVENANCE.md` §14). It says nothing about DRC
  (item 3 is cited separately, below) or LVS.
- **Items 1, 9, 10: cited, `met`, `input_verified: true`** (issue #243; `klt`
  0.7.0 accepts an artifact-anchored generic envelope for items 1, 2, 9, 10,
  klayout-tools#2843). Each envelope declares `"t1_item": N` and binds an
  inventory by path and hash; the manifest pins that same hash, so the row
  goes `stale_evidence` if the inventory changes. The inventory lists every
  member file with its sha256 and `inventories.py --check` fails CI, naming
  the file, when a member changes, appears or vanishes without regenerating
  (item 2's citation is untouched).
  - **Item 1**: `design/vco.sch`, `design/vco.spice`, `design/netlist.sh`.
    **`design/netlist.sh --check` (xschem + PDK) does NOT run in signoff CI**,
    and the envelope `summary` says so: the row attests both files are the
    inventoried bytes, not that the netlist was re-derived today. Run the
    gate wherever xschem and the PDK exist.
  - **Item 9**: every `sim/*/testbench/*` template, the runner script(s) that
    reference it, the PDK pin (`sim/pdk.json`) and the klt version.
    Oscillator-core and phase-noise benches whose graded runs are blocked
    (#50, #53, #94) are listed `shipped-but-not-yet-graded` with `blocked_by`
    rather than omitted; the known-answer method-check benches are
    `shipped`. This proves the benches ship, not that any spec row is met.
  - **Item 10**: `README.md`, `LICENSE`, `spec/target-spec.md` with its
    DR-003/DR-004 decision records, the CI workflows, `check-all.sh`, and
    the validating command `.github/scripts/check-all.sh test`. Editing any of
    those requires `python3 -I signoff/inventories.py --regen` and a
    re-rendered `t1-report.json`.
  - Editing **any** member of the three inventories: follow
    [`pin-safety.md`](pin-safety.md) — the audit of record and the only
    sanctioned edit path (triage regex, exact inventory-derived member list,
    `.github/scripts/regen-signoff.sh`, verify).
- **Item 3 (DRC clean): cited, `met` (issue #242).** The evidence is the same
  envelope, `layout/drc/vco-drc-ihp.json` (IHP's primary runset
  `ihp-sg13g2.drc`, `status: clean`, 0 violations, `coverage_assertion`
  590/590 satisfied), pinned to the same `layout/vco.gds` content hash, which
  renders `input_verified: true`. Item 3 requires the claimant to disclose
  coverage, quoted here from the report's `citation.coverage` and the
  envelope's own `coverage` block:
  - `layers_in_stream_without_rules`: `[]`
  - `rules_skipped`: `[]`
  - `deck_scope`: `[]`

  **Empty means the tool reported nothing. It does not mean the deck covers
  everything**: `deck_scope` is empty because the tool did not enumerate DRM
  chapters for this deck, and `klt signoff` grades `status: clean` alone. The
  limits that hold regardless are: this is the **primary runset only** (the
  separate `density.drc` reports 9 findings and `sg13g2_maximal.drc` reports
  4 `NW.e` findings, neither covered by this citation); it is a block-level
  result on `layout/vco.gds`; the report was produced by a post-tag source
  build (`provenance.klt_version` `0.6.0+g70dee3b679a6`, deck
  `released: false`) while the pin was `0.6.0` then (now `0.10.10`). The 16-chapter / 37-layer lists
  in `layout/PROVENANCE.md` §12 belong to the curated-deck report
  `layout/drc/vco-drc.json`, not to this envelope (correction note there).
- **Item 4 (LVS): not cited.** The device-aware LVS (`layout/lvs.sh`, IHP's
  own runset plus the reviewed label-order step from #80) now reaches
  **`match`** on the cross-reference. IHP's runset as shipped still reports
  `mismatch`, and its strict top-port check still logs three port-name
  findings (#162; `layout/PROVENANCE.md` §14.6). No `klt`-format LVS report
  exists to cite: the curated-deck route never could run this compare
  (klayout-tools#2849; `layout/PROVENANCE.md` §14.5), and the sanctioned
  route — `klt lvs --engine klayout-runset` (klayout-tools#2870) — needs a
  PDK host (#266). **The grading side is unblocked, since the 0.9.2 pin** (issue
  #416): `signoff_runset.PINNED_RUNSETS` at klt 0.10.10 (re-read at the pin,
  issue #635) allowlists the
  `ihp-sg13g2` LVS runset at
  `sha256:e01bcb1ec5858e8069bade8f7fd7ec28c1026fc2fd0590e8f611d3398a5bbbd7`
  — IHP-Open-PDK `v0.3.0`, commit `5cccb161f7492697cfa52eb14dc03beb00bdca9e`,
  over `ihp-sg13g2/libs.tech/klayout/tech/lvs/sg13g2.lvs` (reviewed in
  klayout-tools#4309; also listed by `klt signoff --describe-grader` under
  `pinned_runsets`). A runset report produced against that revision can now
  grade; producing it is #417/#266's work, not this manifest's.

Earlier records rendered all 11 items `unmet` because no evidence envelope
existed yet. That absence, not the spec's ratification state, was why.
`spec/target-spec.md` is now fully ratified (DR-003: nine rows RATIFIED
as targets; DR-004: rows 0/3/7, the three DR-003 left open) — and a
ratified target is explicitly *not met by any measurement*, so the
ratification state moves no row of this report. Per issue #34: an
all-`unmet` manifest is the honest
machine-readable statement of the gap — never hold the manifest back
until the block is further along, and never cite an envelope that does
not actually support an item just to make a row go green.

## The manifest contract

- **`kind: "analog"`** — confirmed against the block, not taken from the
  issue: `spec/target-spec.md` declares a *single free-running LC
  voltage-controlled oscillator* and `spec/porting-plan.md` §2 confirms
  there is no digital partition (no divider chain, no RTL). A
  mixed-signal declaration would be wrong here.
- **`evidence`** — the map from item id to evidence entry. Item 2 is the
  one entry so far (above). Cite every entry honestly:
  - **File-backed** — `{"file": "<repo-root-relative path>", "content_hash": "sha256:<hash>"}`.
    Every citation MUST pin `content_hash` to the committed artifact it
    was produced against (`provenance.input.content_hash` of the cited
    `klt` envelope — see `docs/cli/signoff.md` → "Tier-verdict report"):
    an unpinned citation cannot have its freshness verified, and a
    passing report against last week's netlist is evidence of nothing.
    A mismatched pin renders the item `unmet`/`stale_evidence`.
  - **Command-backed** — `{"command": [<argv>], "cwd": ..., "content_hash": ...}`:
    `klt signoff` runs the command and grades that run's own exit status
    and stdout.
  - **Item key discipline** — bare `"<id>"` for every item on this
    analog block (per-kind `<id>.<analog|digital>` keys exist only for
    mixed-signal blocks).
  - **Items 1, 2, 9 and 10 accept any passing native envelope** — the
    tool cannot check topical relevance for them, so citing them is this
    repo's responsibility, not the grader's. The honest default is to
    leave them uncited until an artifact genuinely backing each claim
    exists (`docs/cli/signoff.md` → "Items 1, 2, 9, and 10").
  - **Item 11 stays uncited — but the reason changed.** Under the old
    `0.5.0` pin the blocker was the *build*: the item-11 grading rules
    (klayout-tools#2057, plus the per-item build-grading guard of #2201)
    were on klayout-tools `main` but in no release, so a citation would
    have fallen through to rules the running build did not have and could
    have rendered `met` from nothing. **That gate is closed**: every pin
    since `0.6.0` contains #2057 and #2201, and the refreshed report
    proves it mechanically — `build_t1_item_count: 11` equals
    `t1_item_count: 11` and item 11 carries `graded_by_build: true`, so
    the running build has rules for every row the vendored checklist
    renders. The row still renders `unmet`/`no_evidence`, and now for the
    only remaining reason: **there is no evidence to cite.** A
    reproducible layout is committed (item 2; `layout/README.md` lists all 9
    nets, including `VDD`, as routed and labelled), and the device-aware LVS
    cross-reference pairs `VDD`, `0` and the substrate 1:1
    (`layout/PROVENANCE.md` §14, "Supply pairing"). But that is an existing
    artifact, not passing item-11 evidence: no `klt erc` supply-spec run
    exists, and no `klt lvs` report (hence no `power_connectivity` block)
    exists — the curated-deck route cannot run this compare at any pin
    (klayout-tools#2849; `layout/PROVENANCE.md` §14.5), and the runset
    route, whose grading the runset allowlist unblocks (item 4 above),
    still needs a PDK host (#266). Strict top-port LVS findings remain open (#162). So item 11 has
    nothing to point at — the same "has a row, even
    if unmet" state issue #34 requires. Cite it when a real `klt erc`
    envelope exists, not before. Item 11's blocking work is tracked in
    the companion issue; its known upstream friction for full-custom
    analog is also on file (klayout-tools#2234, #2192) — #2234's
    `ties[].tap_boxes` form and #2255's `well_layer: null` +
    `well_boxes` form are both present in the refreshed checklist, so
    they are declarable rather than structurally unreachable now.

## Item 6 (Monte Carlo): the declared statistical row set

Item 6 renders `unmet` / `no_evidence` and stays uncited. The checklist says an
analog partition always requires Monte Carlo evidence, so this block cannot
close it by statement. What exists is a classification and a plan, not
evidence (issue #244):

- **Row set, per DR-007 (proposed):** the statistical rows of
  `spec/target-spec.md` are **1, 2, 3, 4, 5, 6, 7, 9**. Rows 0, 8, 10 and 11
  are corner-bounded. Reasons are in
  `spec/decision-records/DR-007-statistical-row-classification.md`.
- **Covered by the planned campaign:** rows 1, 2, 3, 5, 6, 7, 9
  (`sim/oscillator-core/yield/README.md`). **Declared gaps: row 4** (no
  per-sample phase-noise estimator exists), and — since 2026-11-18 — rows 5
  and 9, whose graded measurements are owned by the open benches **#362**
  (tank Q) and **#363** (supply pushing); this campaign consumes whatever
  those benches define and declares the gap naming them rather than
  measuring a competing bench (issue #244 AC 4d).
- **Declared in `manifest.json` under `spec_rows."6"`** (klt 0.10.10 grades the
  field, as every pin since 0.7.0 has; read from `klayout_tools/signoff.py` `_read_spec_rows`; the
  klayout-tools#2908 field the pin `0.6.0` did not read). The value is a list
  of objects, not bare numbers: `{"id": "<row>", "gap": "<reason>"?,
  "ratified": bool?}`. Rows 1, 2, 3, 6, 7 are declared covered, rows 4, 5 and
  9 are declared with a `gap` reason, and every row carries `"ratified":
  false` because DR-007 is still **proposed**: an unratified row keeps item 6
  off `met` (it lands in `unratified_rows`), though it does not stop that
  row's own citation from grading `met`. Flip `ratified` to `true` when
  DR-007 is ratified.
- **The run landed and item 6 now cites it (2026-11-15).** `sim/oscillator-core/yield/`
  ran the anchor-1 campaign (3216 fleet units: seed control, process and
  mismatch instruments at N = 400, seed 244, `seed_scope: shared`, plus both
  negative controls; record `sim/oscillator-core/records/20261115-190000-0b056b1-yield-anchor1-run.md`).
  `signoff/manifest.json` item 6 cites the six `klt yield` envelopes
  (multi-citation, rows tagged 1 / 2 / 7), and `signoff/t1-report.json` is
  re-rendered at the pin. Item 6 read `unmet` / `check_failed` after anchor
  1: `failed_rows` 1 and 2 — the DR-006 shortfall, sampled (band centre
  4.00 GHz against the 4.5 GHz floor; ratio 1.109 against 1.15) —
  `uncovered_rows` 3, 5, 6, 9 (stages S2–S4 then unrun), `declared_gaps`
  row 4, and every declared row under `unratified_rows` because DR-007 is
  still **proposed**. The row-7 evidence itself is a 400/400 pass with its
  negative control detected and `sample_size.verdict = sufficient`, and
  both row-7 citations grade `met` (2026-11-17): the item-6 `content_hash`
  pins now hash the samples document each envelope names, which is what
  `klt yield` grading verifies — the initial pins hashed the envelope files
  instead and rendered `stale_evidence`. `ratified: false` does not block a
  citation from grading `met`; the unratified caveat stays on the item, not
  the citation — superseding the #295-policy wording in the append-only run
  record
  `sim/oscillator-core/records/20261115-190000-0b056b1-yield-anchor1-run.md`
  (written 2026-11-15, before the repinned render). Flip `ratified` to
  `true` when DR-007 is ratified.
- **The AC 4c stages ran and rows 3 and 6 are covered (2026-11-18).**
  `sim/oscillator-core/yield/` ran S2 (row 3: the four mid-window points,
  both instruments, 1600/1600 units each), the row-6 decision-rung ladder at
  RREF 71k with its known-bad control, the deterministic S4 inductor
  sensitivity, and the seed-245 mismatch extension (N = 4200) that re-sizes
  the first mismatch ladder draw's `insufficient` verdict (extend with a new
  seed, never argue around); record
  `sim/oscillator-core/records/20261118-050000-0fa456b-yield-ac4c-stages.md`.
  `signoff/manifest.json` item 6 now cites sixteen envelopes (rows tagged
  1 / 2 / 3 / 6 / 7; the ten new citations' `content_hash` values hash the
  samples documents their envelopes name). The fresh render reads
  `failed_rows` 1 and 2, **`uncovered_rows` empty**, `declared_gaps` rows
  4, 5, 9, `row_sources` 3, 6, 7 asserted. What the new evidence says:
  row 3's Kvco-mean floor fails on the merits (~242 MHz/V against the 381
  floor — the DR-006 shortfall again) while chord nonlinearity, window
  coverage and single-signedness pass both instruments; row 6 passes process
  400/400 with its control detected and grades a conservative lower-bound
  yield of 0.9186 under mismatch — a miss on its merits, in DR-006's lane;
  S4 bounds gap G1 (the inductor has no statistical model): its measured
  error class moves the endpoints at most −3.7 %/+3.4 % and cannot close the
  row-1 band-centre miss. Every number is a 27 C anchor number on the
  documented `selft=0` body (ngspice-47 deviation; no hot-corner claim).
- **Citing evidence later:** a `klt yield` report only counts if its own
  `sample_size.verdict` is not `insufficient` and its negative control is
  detected (`sim/oscillator-core/yield/README.md`). Item 6 is not met by any
  report that omits either.

## Why the checklist doc is vendored

The tiers checklist is `klt`'s runtime tool data: `klt signoff --manifest`
renders the item skeleton mechanically from the doc, so the checklist and
the grader can never drift.

**The original reason for vendoring is retired.** Released `klt 0.5.0`
(2026-09-15) bundled a **ten-item** checklist, so rendering against the
bundled doc would have silently reported ten items and no item-11 row at
all. The pinned `0.6.0` release bundles the **eleven-item** doc — in fact
byte-identical to the vendored copy below — so that specific failure
mode no longer exists.

**The vendoring stays anyway, for the reason that outlives any one
release**: the checklist a verdict was graded against is part of the
verdict. A render that takes its checklist from whatever the installed
wheel happens to bundle is reproducible only by someone holding that
exact wheel; a render against a committed, hashed copy is reproducible
from a clone of this repo alone. Since klayout-tools#2175 that is
machine-checked rather than asserted: the report carries
`source_doc_content_hash`, so the committed record now names the exact
checklist bytes it was graded against and CI's byte-drift gate fails the
moment the vendored doc and the record disagree. `signoff/README.md`'s
commands and `.github/scripts/check-signoff.sh` therefore both keep
passing `--tiers-doc signoff/design-evidence-tiers.md` — the documented
vendoring pattern (`docs/cli/signoff.md` → "Where the tier doc comes
from", `KLT_TIERS_DOC`). Retiring the vendoring in favour of the wheel's
bundled doc would be a separate, deliberate decision; it is not implied
by the pin bump.

**Provenance** (keep updated on every refresh):

| Field | Value |
|---|---|
| Source | `2AMLogic/klayout-tools` `docs/design-evidence-tiers.md` |
| Pinned at | the checklist bundled in the `klayout-tools==0.10.10` wheel (`klayout_tools/data/design-evidence-tiers.md`), i.e. the doc as of upstream tag `v0.10.10` (refreshed from `0.9.2` / `d9287ec9…` on 2026-12-26, issue #635) |
| File SHA-256 | `ac9a88856243cac0ee170e57d6268f102060c1f4f3511cec71353d4ae3eb67c7` |
| Last doc-touching upstream commit | `c91a87fac30bf0069c788d9cd7f5f00b67458280` (2026-12-09, "feat(signoff): grade a declared gap on T1 item 7"; the last commit touching `docs/design-evidence-tiers.md` at or before `v0.10.10`) |
| License | Apache-2.0 (klayout-tools is Apache-2.0; this copy is verbatim, unmodified) |

This copy is byte-identical to the checklist bundled inside the pinned
`klayout-tools` wheel pinned as `0.10.10` (`klayout_tools/data/design-evidence-tiers.md`,
same SHA-256), so the vendored doc and the pinned build agree by
construction — verified by extracting the file from the `uvx --from
"klayout-tools==0.10.10"` environment and byte-comparing it with the file
at upstream tag `v0.10.10`, not inferred from the tag.

What the 2026-12-26 refresh brought (1116 → 1213 lines; the item list is
unchanged at eleven): item 3's opt-in `require_coverage_disclosure` and the
`--max-violations` exclusion; item 4's power-domain declaration, the derived
FinFET supply verdict, the `device_census.reference_source` requirement and
sky130 in the runset allowlist; item 5's model-run bound rule; item 6's
`spec_rows."6.digital"` form and "declared gaps keep blocking T1"; item 7's
runset-PEX parasitics requirement. None moves this block's verdict: every
T1 item kept its status and reason across the re-render (the PR for #635
lists before and after). The 0.10.10 render also carries fields the 0.9.2
record lacked — `deck_drift` on items 2 and 3, `input_verified` on each
citation, and a `yield_campaign` block on item 6's check — which is why the
record changed without a grade changing.

**Upgrade procedure**: copy the newer doc from klayout-tools verbatim,
update the provenance table, then refresh and commit `t1-report.json`
(the byte-drift gate forces exactly this — the report pins the checklist
it was graded against, and a checker that is not also checking "which
checklist said so" is checking half the question). A newer doc may also
outrun the pinned build (`graded_by_build`, klayout-tools#2201): an item
the pinned `klt` has no rules for renders `unmet` whichever way it is
cited, so guard new-item citations behind a matching klt pin bump. Since
#2201 that condition is readable straight off the record rather than
reasoned about — compare `build_t1_item_count` against `t1_item_count`
(equal, `11` and `11`, on the current record) and check each row's
`graded_by_build`.

## The verdict of record and its drift gate

`t1-report.json` is the **current** verdict — a rolling record, not an
append-only `sim/`-style measurement (git history is its own archive).
It is refreshed deliberately, in the same commit as whatever change
re-grades the block:

```bash
.github/scripts/regen-signoff.sh
```

The pin is stated once, in `.github/klt-version` (see
`.github/klt-version.md`); CI and the checker both read it, and the
checker refuses to grade under a different `klt --version`. The regen
wrapper picks the pinned release itself — the ambient `klt` when it
matches the pin, `uvx --from "klayout-tools==$(cat .github/klt-version)"`
otherwise — so no host-wide install is ever needed. To run the checker
the same way:
`uvx --from "klayout-tools==$(cat .github/klt-version)" bash .github/scripts/check-signoff.sh`.

`.github/scripts/check-signoff.sh` (self-tested by
`test-check-signoff.sh`, both run in CI — a checker that cannot fail is
indistinguishable from no checker at all) re-renders and byte-compares on
every push and PR. "Runs clean" follows `docs/cli/signoff.md`'s
exit-code contract: exit 0 (all items met) and exit 3 (ran successfully,
at least one item unmet) are both successful renders — an all-unmet
report is a correct verdict, not a CI failure. The payload gates on its
own fields (`block`, `kind`, `schema_version`, 11 rendered items, no
error envelope), not the exit code alone.

### T1 direction gate (`--base`, issue #449)

Byte-drift alone grades self-consistency, not direction: a change whose
purpose is unrelated to signoff can silently drop T1 items from `met`
and re-render a matching record, and nothing in CI used to say so. So
on `pull_request` and `merge_group` runs (`.github/workflows/signoff.yml`,
full-history checkout) the checker also takes `--base REF` — typically
`origin/$GITHUB_BASE_REF` or the merge queue's trial-merge base sha —
resolves the merge-base, reads its committed `signoff/t1-report.json`
(no second `klt` render: the base's record is already gated
byte-identical to its own fresh render), and after the byte-drift check
passes, fails if:

- any `tier == "T1"` item went `status == "met"` → any non-`met` status
  (or disappeared from the report), **even when another item became met
  and `t1_met_count` stayed equal**; or
- `t1_met_count` decreased relative to the merge-base report.

Only `tier == "T1"` rows are compared (integer `id`); the T2–T4 summary
rows carry `id: null` and are never gated. `push` to `main` runs the
bare form (no `--base`), matching `sim-append-only` and `spec-dr`.
Local use: `.github/scripts/check-all.sh signoff --base origin/main`
(the `all` aggregate forwards `--base` the same way).

**Deliberate regressions opt out with a commit trailer.** Evidence can
be legitimately retired (a superseded record, a re-scoped item), so the
gate is a speed bump, not a wall: a commit message in
`merge-base..HEAD` carrying

```
Allow-Signoff-Regression: <id[,id...]>: <non-empty reason>
```

(e.g. `Allow-Signoff-Regression: 2, 3: retiring stale layout pins
pending DR-006`) exempts the listed item ids. The opt-out succeeds only
when **every** regressed item id is listed with a non-empty reason — a
trailer with an empty reason allows nothing — and the pass prints
`OK (opt-out): T1 item(s) …` naming the ids so the bypass is visible in
the CI log. A commit trailer (not a PR-body marker) because the gate
also runs on `merge_group` events, where
`github.event.pull_request.body` does not exist, and in offline
`check-all.sh` runs; it leaves no stale in-tree allowlist to clean up.

### Layout-evidence digest gate

`.github/scripts/check-layout-evidence.sh` (self-tested by
`test-check-layout-evidence.sh`; separate `layout-evidence` CI job, no klt,
no PDK) hashes `layout/vco.gds` and requires every layout record that
vouches for it to carry the same digest, keyed on an explicit field path
(`layout/vco_manifest.json` `artifact.digest`, the `layout/drc/` and
`layout/lvs/` records' input `content_hash`). The per-device `gds_digest`
entries in the manifest describe sub-streams and are out of scope. It fails
closed on a missing record or digest field, and on failure names the stale
record and says to regenerate via `layout/generate.sh`, `layout/drc.sh`,
`layout/lvs.sh`. A new record that cites the GDS must be added to the
checker's table.

The self-test grades throwaway copies of the tree. Since the first citation
outside `signoff/` (#62), each copy also carries every file the manifest
cites, plus the artifact each cited envelope names as its input.
`input_verified` re-hashes that artifact, so a copy without it would render a
different report, and the "pristine tree passes" case could never pass. The
"tampered record" case now rewrites `t1_met_count` whatever its current
value, so it stays a real tamper as the count moves.

**The build identity is now in the record, not in prose.** The former
"known field gap" section here described what `klt 0.5.0` could not
report; the `0.6.0` pin closes it. The committed record now carries the
fields klayout-tools#2175/#2176/#2201 added, and they say this:

| Field | Value on the current record | What it settles |
|---|---|---|
| `build.version` / `build.package_version` | `0.10.10` / `0.10.10` | which `klt` graded this verdict — no longer inferred from the CI install step |
| `build.git_tag` / `build.is_release` | `v0.10.10` / `true` | the grading build is the tagged PyPI release, not a working copy |
| `build.dirty` | `false` | no uncommitted tool changes in the grading build |
| `build.grading_ruleset_id` | see the record's `build` object (`signoff/t1-report.json`) | the grading rules themselves are hashed, so a rules change is drift even at an unchanged version string |
| `source_doc_content_hash` | `sha256:ac9a8885…b67c7` | the exact checklist bytes graded — matches the vendored doc's SHA-256 above |
| `build_t1_item_count` vs `t1_item_count` | `11` vs `11` | the build has rules for every row the checklist renders; nothing is graded by a build that lacks rules for it |
| `items[].graded_by_build` | `true` on all 11 T1 rows | per-row confirmation of the same, including item 11 |
| items 2 and 3 `citation.deck_drift` | `state: "unverifiable"`, `running_deck_content_hash: null` | new in 0.10: the cited deck re-read on the grading host. The record carries the clone-only reading (second gotcha below) |

The version cells above are a snapshot of the record at the current pin
(`0.10.10`, `.github/klt-version`) as of this writing, not a restatement
of the pin: on the next pin bump the record — not this table — is what
changes and is authoritative, and the two version cells should then be
re-read off the new record. The `grading_ruleset_id` is quoted nowhere
above for exactly that reason: it is an opaque digest that changes with
every rules release, so the table points at the record's own `build`
object instead of a value that cannot stay current in prose.

So the three things previously held together by prose plus a CI install
step — which build graded the record, which checklist it graded against,
and whether the build actually had rules for every row — are each
machine-readable off the committed JSON, and the CI byte-drift gate fails
the moment any of them moves.

**One gotcha when re-rendering locally.** `build.package_version` alone
does not identify the release: a git build of klayout-tools can report
`package_version: "0.7.0"` while carrying different grading rules and a
different bundled checklist (it self-reports the difference as
`version: "0.7.0+g<sha>"`, `git_tag: null`, `is_release: false`, and a
different `grading_ruleset_id`). Such a build satisfies a
pinned-version requirement in an already-provisioned environment
but renders a record that byte-drifts against CI. Render from a clean
pinned environment — `.github/scripts/regen-signoff.sh` does this itself
(the ambient `klt` when it matches `.github/klt-version`, else
`uvx --from "klayout-tools==$(cat .github/klt-version)"`; a throwaway
uvx environment is enough) — and, before committing, check that the
record says `"git_tag": "v$(cat .github/klt-version)"` (the tag of the
pinned release, whatever version that currently is) and
`"is_release": true`.

**A second gotcha, since the 0.10 pin: render where the producing host's
PDK path is absent.** The 0.10 render discloses `deck_drift` on each DRC
citation, and for the `klayout`-engine report (`layout/drc/vco-drc-ihp.json`,
which records the IHP runset's deck as an absolute path from the host that
produced it) it hashes that path **when it exists on the grading host**.
Where it does — a worker whose image carries the PDK install at that same
path — items 2 and 3 read `state: "current"` with the running deck's hash;
on a fresh clone or the CI runner they read `state: "unverifiable"` with
`running_deck_content_hash: null`, and nothing else in the render differs.
The record of record is the clone-only render (the checker needs no PDK, and
CI is the gate), so regenerate with that path unresolvable or the committed
record drifts against CI by exactly those four lines
([klayout-tools#11337](https://github.com/2AMLogic/klayout-tools/issues/11337)).
On this project's dispatch workers, which carry that PDK install, that means
checking the fresh record's two `deck_drift` blocks read `unverifiable`
before committing it.

## Sources

- `klayout-tools` grader contract: `docs/cli/signoff.md` → "Tier-verdict
  report" (2AMLogic/klayout-tools).
- T1-T4 ladder and the 11-item checklist: `docs/design-evidence-tiers.md`
  (2AMLogic/klayout-tools) — the vendored copy above.
- This block's gap-to-T1 tracker: issue #3 (this report is its verdict
  of record; the hand-maintained checkbox list is retired).
- Fleet roll-up consuming this manifest: 2AMLogic/2am#956.
