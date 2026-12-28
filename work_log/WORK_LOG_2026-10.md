# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-28

- **PR #274**: test(sim): capture per-caller output in the concurrent record-id self-test
- **Issue #273** (closed): test flake: record-id-selftest concurrent distinct count fails on sim-append-only
- **PR #271**: chore(signoff): vendor klt 0.8.0 tiers checklist and re-render t1-report
- **Issue #270** (closed): T1 grading: re-vendor the v0.8.0 checklist doc (signoff/design-evidence-tiers.md is still klt v0.6.0's) and re-render t1-report.json
### 2026-10-27

- **PR #269**: docs(friction): rerun runnable ledger workarounds at 0.8.0 and dry-run supply_v requests
- **Issue #264** (closed): Bump klayout-tools pin 0.6.0, 0.7.0, 70dee3b679a6 → 0.8.0
- **PR #265**: build: bump klayout-tools pin to 0.8.0 and re-verify friction ledger
- **PR #262**: feat(signoff): generate and gate the T1 item 8 characterization report
- **Issue #261** (closed): T1 item 8 (characterization report): aggregate the 12 ratified rows into one current characterization record

### 2026-10-23

- **PR #258**: feat(sim): store tank A/B outputs as per-unit archives and commit live manifest
- **PR #257**: feat(sim): store tank A/B raw outputs via the artifact writer
- **PR #256**: test: build no-python3 stub dir without readlink -f
- **PR #254**: feat(sim): manifest-forward evidence writer and offline manifest gate
- **Issue #255** (closed): CI lint: 'dispatcher no python3' self-test fails on main (rc=2 but 'python3 not found' not matched)
- **Issue #253** (closed): Adopt the common artifact store for sim evidence (manifests in git, bytes via klt artifact)

### 2026-10-17

- **PR #251**: docs(friction): record klt 0.7.0 batch runs reaching the fleet
- **PR #249**: docs(friction): record klt 0.7.0 retirement attempts and keep six workarounds
- **PR #247**: docs(spec,sim): classify statistical spec rows and plan the Monte Carlo yield campaign
- **PR #246**: feat(signoff): cite T1 items 1, 9, 10 with artifact-anchored inventories
- **PR #245**: feat(signoff): cite DRC envelope for T1 item 3 with coverage disclosure
- **PR #241**: refactor: share one IHP-Open-PDK resolver across layout and EM extraction
- **Issue #250** (closed): Investigate: klt sim --backend batch ran locally with no environment.remote job id (klt 0.7.0)
- **Issue #248** (closed): Follow-on from PR #246: retire klt-friction workarounds for ledger entries now closed upstream in 0.7.0
- **Issue #243** (closed): T1 items 1, 9 and 10: cite artifact-anchored evidence (design-source, testbench and hygiene inventories)
- **Issue #242** (closed): T1 item 3: cite the clean IHP-native DRC report in signoff/manifest.json, with its coverage disclosed
- **Issue #240** (closed): Consolidate the four copied IHP-Open-PDK resolution blocks (layout + EM extraction) into one sourced helper

### 2026-10-16

- **PR #71**: fix(netlist): pass -x to xschem so batch netlisting is headless

### 2026-10-15

- **PR #236**: ci: wire layout-evidence self-test into check-all.sh (fixes test-wiring on main)
- **Issue #235** (closed): CI: test-wiring fails on main — test-check-layout-evidence.sh has no check-all.sh target or test-wiring.tsv row

### 2026-10-14

- **Issue #43** (closed): README: embed the fleet burndown chart (one line)

### 2026-10-13

- **PR #108**: ci: gate layout records' GDS digests against committed vco.gds
- **Issue #106** (closed): ci: gate layout records' GDS digests against the committed layout/vco.gds (PDK-free)

### 2026-10-11

- **PR #231**: ci: fail when a shell self-test is not wired into check-all test (orphan-test guard)
- **Issue #228** (closed): ci: fail when a self-test script is not wired into any check-all gate (orphan-test guard)
- **Issue #218** (closed): Guard parity: clock sleep tool blocked as unknown
- **PR #230**: ci: accept optional model-overlay role in model-inputs gate
- **Issue #221** (closed): ci: validate retained model-overlay inputs from the current simulation writer
- **PR #227**: sim: validate complete EM comparison inputs before publishing evidence
- **Issue #224** (closed): sim: validate complete EM comparison inputs before publishing evidence
- **PR #226**: sim: reserve EM comparison record ownership before opening outputs
- **Issue #225** (closed): sim: reserve EM comparison record ownership before opening outputs

### 2026-10-10

- **PR #223**: fix(currency): history-independent record-currency index (#213)
- **Issue #213** (closed): Record currency depends on clone-local commit availability

### 2026-10-10

- **PR #220**: ci: run raw-trace gate fixture in grading-fixture dispatcher
- **Issue #212** (closed): Guard telemetry: preserve stash scope protection
- **Issue #217** (closed): ci: run the phase-noise raw-trace regression in the shared grading fixtures

### 2026-10-10

- **PR #216**: sim: validate passive-tank candidate paths and finite sizing
- **PR #215**: sim: propagate passive-tank fleet collection failures to exit status
- **PR #214**: fix(sim): reserve surrogate bench evidence before publication
- **PR #211**: ci: run the OSDI staging regression through the shared check runner
- **PR #208**: sim: preserve suffixed directory identities in currency citation lookup
- **PR #207**: sim: reject empty tank evidence inventories in strict analysis
- **PR #204**: sim: reserve tank A/B record namespaces before fleet submission
- **PR #205**: ci: fail Python test gates when discovery finds zero tests
- **PR #201**: Install ratification reviewer trees; correct DR-003/004/005 Status (#99)
- **PR #200**: docs: README status points to DR-006 gate, not closed #93
- **PR #197**: ci: scan paired deck integrity for unrecognized record names
- **Issue #210** (closed): sim: propagate passive-tank fleet collection failures to exit status
- **Issue #209** (closed): sim: validate passive-tank candidate paths and finite sizing
- **Issue #206** (closed): sim: reject empty tank evidence inventories in strict analysis
- **Issue #203** (closed): sim: reserve tank A/B record namespaces before fleet submission
- **Issue #202** (closed): ci: fail Python test gates when discovery finds zero tests
- **Issue #199** (closed): docs: README/sim README still describe closed #93 as in-flight; point to DR-006 gate
- **Issue #195** (closed): sim: preserve suffixed directory identities in currency citation lookup
- **Issue #194** (closed): ci: scan paired deck integrity even when a record name is unrecognized
- **Issue #191** (closed): sim: reserve surrogate bench evidence before publication
- **Issue #190** (closed): Review temporary-fixture write guards
- **Issue #189** (closed): Review temporary-directory cleanup guards
- **Issue #182** (closed): ci: run the OSDI staging regression through the shared check runner
- **Issue #99** (closed): Install ratification/ee-key and ratification/market-key reviewer trees (product#151)

### 2026-10-10

- **PR #193**: sim: validate every surrogate probe sample before domain classification
- **PR #188**: fix(supply-stage2): validate finite numbers before grading (#175)
- **PR #187**: sim: compare complete captured model identities in the supply report
- **PR #186**: spec: DR-006 (proposed) resolving the row-1/row-2 shortfall for the bn=substrate varactor
- **PR #185**: docs: reconcile current LVS, supply and OSDI blocker descriptions
- **PR #181**: sim: OSDI-free charge-based varactor surrogate for transient screening (#179)
- **PR #180**: sim: stage, validate and atomically publish OSDI outside the PDK (#96)
- **PR #178**: sim: apply the fleet guard to DR-004 stage-2 parent drivers (#176)
- **PR #174**: ci: reject malformed paired simulation reports in the deck integrity gate
- **PR #169**: sim: run-local svaricap dsubw vj overlay (IHP-Open-PDK PR #1102), retire tnom workaround
- **PR #172**: ci: reject paired report/deck digest mismatches at evidence consumption
- **PR #170**: sim: EM post/fit preflight all geometries and publish staged outputs
- **Issue #192** (closed): sim: validate every surrogate probe sample before domain classification
- **Issue #175** (closed): sim: reject malformed numeric inputs before supply escalation arithmetic
- **Issue #177** (closed): sim: compare complete captured model identities in the supply report
- **Issue #184** (closed): spec: author DR-006 resolving the row-1/row-2 shortfall for the bn=substrate varactor (#93 handoff)
- **Issue #183** (closed): docs: reconcile current LVS, supply and OSDI blocker descriptions
- **Issue #179** (closed): sim: OSDI-free charge-based varactor surrogate for transient/ISF screening while #94 is blocked
- **Issue #96** (closed): sim/tools/build-osdi.sh overwrites the shared PDK's mosvar.osdi without checking the host ngspice's OSDI ABI
- **Issue #176** (closed): sim: apply the fleet guard to DR-004 stage-2 parent drivers
- **Issue #173** (closed): ci: reject malformed paired simulation reports in the deck integrity gate
- **Issue #95** (closed): sim: PDK dsubw junction model (vj=0.1) goes NaN above ~52 C once bn is on the substrate -- row 11's +125 C cannot be simulated with the card as shipped
- **Issue #143** (closed): ci: reject paired simulation report/deck digest mismatches at evidence consumption
- **Issue #167** (closed): sim: preserve EM post/fit outputs when geometry inputs are incomplete
- **Issue #166** (closed): sim: validate passive-tank measurements and retained request corner coverage
- **PR #168**: analyze.py: validate tank corners and report request coverage (#166)
- **PR #164**: sim: refuse local multi-point grids when batch backend is exported
- **PR #165**: tests: known-answer tests for verify, lvs_break, ihp_deck_facts
- **PR #163**: feat(layout): label-ordered inductor terminal step for LVS (L1 mirrored spiral, #80)
- **PR #159**: sim: validated checkpoint reuse when restarting the PVT sweep
- **PR #158**: sim: validate phase-noise raw waveforms before ISF extraction
- **Issue #160** (closed): sim: refuse local multi-point PVT grids when the batch backend is exported
- **Issue #161** (closed): ci: known-answer tests for verify.py, lvs_break.py, ihp_deck_facts.py and measure_ports.py
- **Issue #80** (closed): lvs: IHP sg13g2.lvs orders inductor terminals by x position, so mirrored spiral L1 compares with its windings reversed (blocks #62 LVS match)
- **Issue #154** (closed): sim: reuse validated completed points when restarting the long PVT sweep
- **Issue #157** (closed): sim: validate phase-noise raw waveforms before ISF extraction

### 2026-10-09

- **PR #156**: sim: require exact corner identities for the global row-3 verdict
- **PR #152**: sim: reject decimal overflow in oscillator waveform validity (#151)
- **PR #150**: ci: require PDK and OSDI identities in model-input captures
- **Issue #153** (closed): sim: require exact corner identities for the global row-3 verdict
- **Issue #151** (closed): sim: reject decimal overflow in oscillator waveform validity checks
- **Issue #148** (closed): ci: require PDK and OSDI identities in model-input captures

### 2026-10-09

- **Issue #146** (closed): docs: track filed klayout-tools friction in a checked ledger tied to the klt pin
- **PR #147**: docs: track filed klayout-tools friction in a checked ledger tied to the klt pin
- **Issue #93** (closed): design: re-tune the tank against the corrected varactor bn=substrate netlist (band centre fell to ~4.3 GHz, tuning ratio ~1.11; #79 follow-up)
- **PR #145**: design: #93 tank re-tune vs bn=substrate netlist -- no defensible candidate, decision needed
- **Issue #139** (closed): ci: verify retained model-input manifests against committed snapshots
- **PR #142**: ci: verify retained model-input manifests against committed snapshots
- **Issue #138** (closed): ci: verify grader constants agree with ratified spec bounds
- **PR #141**: ci: verify grader constants agree with ratified spec bounds
- **Issue #137** (closed): sim: reject non-finite and incomplete phase-noise measurements
- **PR #140**: sim: reject non-finite and incomplete phase-noise measurements
- **Issue #122** (closed): ci: compute which sim records are current vs superseded against design/vco.spice
- **PR #128**: ci: compute sim record currency against design/vco.spice (#122)
- **Issue #129** (closed): analysis: PDK-free analytic tank screen to prune the #93 re-tune while the OSDI path (#94) is blocked
- **PR #130**: analysis: PDK-free analytic tank screen with A/B known-answer test
- **Issue #126** (closed): ci: add job timeouts and SHA-pinned actions to all workflows
- **PR #131**: ci: add job timeouts and SHA-pinned actions (#126)
- **Issue #132** (closed): ci: run simulator-free grading fixtures in the lightweight gate aggregate
- **Issue #133** (closed): sim: capture stable model inputs before long oscillator and phase-noise runs
- **PR #134**: ci: run simulator-free grading fixtures in test/ci aggregates (#132)
- **PR #135**: sim: capture stable model inputs before oscillator and phase-noise runs (#133)
- **Issue #79** (closed): design: varactor bn (p-substrate) is tied to the tank node in design/vco.sch -- physically unrealizable; correct the schematic and re-run the evidence it moves (blocks #62 LVS match)
- **Issue #88** (closed): ci: enforce append-only sim/ evidence (records, netlist-snapshots, corners) at PR time
- **Issue #89** (closed): ci: require a decision record in the same PR as any spec/target-spec.md edit
- **PR #91**: ci: enforce append-only sim/ evidence at PR time
- **PR #92**: ci: require a decision record with any spec/target-spec.md edit
- **PR #97**: design: tie varactor bn to the substrate (0), correct LVS bn difference, measure tank effect (#79)
- **Issue #98** (closed): ci: shellcheck gate for repo-owned shell scripts
- **PR #100**: ci: shellcheck warning+ gate over tracked scripts (#98)
- **PR #101**: layout: re-run LVS after #79 and re-check the klt gap at 0.7.0 (still mismatch; Part of #62)
- **Issue #102** (closed): sim: reserve unique record namespaces before writing append-only evidence
- **Issue #103** (closed): ci: run PDK-free known-answer measurement checks
- **PR #104**: sim: reserve unique record namespaces before writing append-only evidence
- **PR #105**: ci: run PDK-free known-answer measurement checks
- **Issue #107** (closed): ci: single-source the pinned klayout-tools version
- **PR #109**: ci: single-source the pinned klayout-tools version
- **Issue #110** (closed): Guard telemetry: preserve worktree write confinement
- **Issue #111** (closed): sim: grade ratified row-3 window coverage, slope and chord linearity
- **Issue #112** (closed): sim: grade row-7 swing and cycle-minimum HBT compliance
- **Issue #113** (closed): sim: implement DR-004 stage-2 supply sub-corners and escalation report
- **PR #114**: sim: grade ratified row-3 window coverage, slope and chord linearity
- **PR #115**: sim: grade row-7 swing and cycle-minimum HBT compliance (#112)
- **PR #116**: sim: DR-004 stage-2 supply sub-corners and escalation report
- **Issue #117** (closed): ci: replace package.json test/check:ci/check:all placeholders with the real PDK-free gates
- **Issue #118** (closed): ci: gate the layout and sim Python with py_compile and PDK-free known-answer tests
- **Issue #119** (closed): sim: integrate landed row-7 compliance grading into stage-2 supply comparisons
- **PR #120**: ci: route npm test/check:ci/check:all and CI steps through one gate runner
- **PR #121**: sim: grade row 7 per rail in DR-004 stage-2 supply comparisons
- **PR #123**: ci: python workflow with py_compile, stdlib and klayout known-answer tests (#118)
- **Issue #124** (closed): docs: mark pre-#79 simulation numbers in sim/README.md, design/README.md and README.md
- **PR #125**: docs: mark pre-#79 simulation numbers in READMEs (#124)

### 2026-10-08

- **Issue #82** (closed): sim: require complete voltage coverage before grading tuning curves
- **Issue #83** (closed): sim: reject missing transient measurements instead of reporting zero power
- **PR #86**: sim: reject missing transient measurements instead of reporting zero power
- **PR #87**: sim: require complete voltage coverage before grading tuning curves
- **PR #81**: feat(layout): device-aware LVS runner and record (verdict: mismatch) + signoff item 2
### 2026-10-07

- **Issue #61** (closed): layout: DRC closure for sg13g2-vco GDS (T1 item 1/2, part 2/3)
- **PR #76**: feat(layout): close native DRC with a reviewed coverage assertion

### 2026-10-02

- **Issue #60** (closed): layout: floorplan, device placement and routing — draw sg13g2-vco GDS/OASIS (T1 item 1/2, part 1/3)
- **PR #73**: feat: draw sg13g2-vco layout as a reproducible klt-generated GDS
- **PR #74**: fix: clear the VCTRL tap metal1.space violations and commit DRC evidence
- **PR #75**: fix: drive IHP's own DRC runset to zero findings on the vco layout

### 2026-10-01

- **Issue #63** (closed): Dedup design/run_elaborate.sh's read_osc() into sim/lib.sh's method-checked osc_metrics()
- **PR #72**: refactor: dedup run_elaborate.sh extractors into sim/lib.sh helpers
