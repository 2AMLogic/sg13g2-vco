# `supply-stage3/` — DR-009 stage 3: the supply cross on the fleet (issue #595)

DR-009 requires the full MOS × MIM × HBT × T grid crossed with the three rails (405 model-grid points). The 3.300 V third
is stage 1 (graded, unchanged). Of the other 270 model-grid points, the 18 stage-2 aggregate vertices already ran
(`../supply-stage2-post79/`) and are not re-run. This directory expresses the remaining **252 model-grid points × the
10-point `Vctrl` axis = 2520 units** as four requests. `gen.sh` writes them: it regenerates stage 2 first, derives
stage 3's inputs from stage 2's, and ends in `check_decks.py`, which fails unless every request's deck carries the
sanctioned varactor overlay and nothing else.

```bash
sim/oscillator-core/klt-sim/supply-stage3/gen.sh
```

Then submit with the repository's pinned client (`.github/klt-version`, `0.10.10` since issue #635; read from this
directory as below so the command follows the pin), after the runner check in the next section:

```bash
pin="$(cat ../../../../.github/klt-version)"
uvx --from "klayout-tools==$pin" klt sim --batch-set \
    request-stage3-rail2p970-tneg40p27.json request-stage3-rail2p970-hot125.json \
    request-stage3-rail3p630-tneg40p27.json request-stage3-rail3p630-hot125.json \
    --wait-for-capacity 600 --max-units-per-job 55 -o evidence-overlay --format json
```

| Request | Body | Units |
|---|---|---|
| `request-stage3-rail2p970-tneg40p27.json` | `vco_core_body_rail2p970.spice` | 840 |
| `request-stage3-rail2p970-hot125.json` | `vco_core_body_rail2p970.spice` | 420 |
| `request-stage3-rail3p630-tneg40p27.json` | `vco_core_body_rail3p630.spice` | 840 |
| `request-stage3-rail3p630-hot125.json` | `vco_core_body_rail3p630.spice` | 420 |

## Check the published runner before submitting

A client on the 0.10 line reads the fleet's published image pointer before any upload, so the runner's `klt` and
ngspice versions can be read from a dry run, and dry runs launch nothing. From this directory, with `PDK_ROOT`
pointing at the checksum-pinned IHP-Open-PDK v0.3.0 install (`sim/pdk.json`) and the worker's batch configuration
readable, run the four tuning requests through the pinned client.

```bash
reports=$(./preflight.sh) &&
  jq '{report: input_filename, status, warnings, published_runner}' "$reports"/*.json
```

`preflight.sh` creates a fresh directory for each invocation and stops on the first failed dry run. Before
submitting, inspect all four reports from the successful invocation and record the runner's `klt` and ngspice
versions for each request. Each report must meet the following conditions.

- `status: valid` and `warnings: []`.
- `published_runner.status: match`: the client and the published runner are on one major.minor. This is the
  `klt` skew gate only — it says nothing about the simulator. Under the default `batch.runner_version_check:
  enforce` a skewed client is refused before any upload (`batch_runner_version_mismatch`).
- `published_runner.images[].ngspice_version` readable and equal to the request's `engine_version` (`47`) for every
  image of the request's PDK and region. An image whose pointer publishes no ngspice version reads `null` here,
  and the pin is then deferred to the runner instead of refused before launch: a `valid` dry run with `match` and a
  `null` ngspice version has **not** shown that the fleet can run this deck. Do not submit on that reading.
- `published_runner.status: unknown` with `images: []` means the pointer could not be read, not that the runner
  matches. The read has a 5 s budget and degrades to a stderr warning, so a loaded worker can report `unknown`
  ([klayout-tools#11336](https://github.com/2AMLogic/klayout-tools/issues/11336)); re-run the dry run and submit
  only once it reads `match` with a readable ngspice version.

At `0.10.10` on 2026-12-26 all four requests dry-ran `valid` with no warnings against runner klt `0.10.0` and
ngspice `47` (us-east-1, variants `sky130A`, `gf180mcuD`, `gf180mcuC`, `ihp-sg13g2`): 840 / 420 / 840 / 420 units
in 16 / 8 / 16 / 8 jobs. That is a plan, not a measurement.

`evidence-overlay/` does not exist yet: it is the new output directory of the next submit (see "The old shard maps
no longer match" below). Every request is the committed stage-1 re-measure request with only the differences
`../supply-stage2-post79/gen_requests.py` documents (the rail-edited body, the ngspice-46 operating point as
`options.nodeset`, and `engine_version "47"`) and one of its own: the appended measurements `vtail_min` and
`vtail_max` (issue #634, below).

## Row 7 BVCEO compliance (issue #634)

The condition is `(VDD + Vpp_diff/4) − V(TAIL)_min ≤ 2.2 V`. The four requests measure the minimum and maximum of
`v(tail)` over 5-10 ns. `merge_fleet_units.py` appends them as `vtail_min_V` and `vtail_max_V`, and
`grade_fleet_grid.py` grades the condition over the full 10-point `Vctrl` axis with `osc_bench.sh`'s bound and
sampling bound (tail frequency taken as `2·f_osc`). `report_supply_stage2_fleet.sh --stage3` shows each off-nominal
point's verdict and margin and counts them in its `OVERALL` line.

**Coverage limit.** At most 252 of the 270 off-nominal curves can be graded. The 18 stage-2 vertices are merged as
measured, without a tail minimum, and read `NOT GRADED`; re-measuring them is a decision for #595. The nominal rail
has none either, so the stage-to-stage comparison stays `INSUFFICIENT`. A verdict on the graded curves does not cover
the whole grid.

## The varactor card (issue #628)

| | −40 °C | 27 °C | 125 °C |
|---|---|---|---|
| stage 1, stage 2 (measured, unchanged) | PDK stock card: `vj = 0.1`, read from `$PDK_ROOT` through `sg13_hv_svaricap` | the same | `svar_rd125.spice`: `tnom = 125`, `vj = 0.1` (the ruled `rd` variant) |
| **stage 3 (these requests)** | `svar_overlay.spice`: `vj = 0.3357`, no `tnom` | the same | the same |

[`sim/README.md`, "Model overlay policy"](../../../README.md#model-overlay-policy-svaricap-dsubw-issue-95) makes
the `vj = 0.3357` overlay (IHP-Open-PDK PR #1102) the card of every future graded run, at every temperature, and
rules out `tnom = T` as a production route. The overlay patches a private copy of the PDK libraries, but a fleet deck
reads `$PDK_ROOT` on the runner, so the overlaid subckt travels with the deck, as `svar_loc` already did at 125 °C:

- `svar_overlay.spice` is stage 2's `svar_rd125.spice` with its one `dsubw` card line replaced. The replacement is
  printed by `sim/tools/svaricap_overlay.py` (`overlaid_card()`); `gen_requests.py` restates no card text. So the file
  differs from the model stage 2 ran at 125 °C by exactly `tnom = 125` removed and `vj = 0.1` → `vj = 0.3357`.
- Each `vco_core_body_rail<R>.spice` is stage 2's `_rd125` body with the include renamed to `svar_overlay.spice`, and
  equally stage 2's PDK body with that include added and the 32 varactor instances moved to `svar_loc`. The generator
  checks both by undoing the edits to stage 2's bytes. One body per rail serves both temperature families.
- `check_decks.py` takes decks or requests and fails unless, in the deck's include closure: no line names
  `sg13_hv_svaricap` (which reads the stock card on the fleet image); every diode card is exactly the line
  `svaricap_overlay.py` prints; and the deck instantiates a subckt the closure defines once and that holds that card.
  `tests/test_supply_stage3.sh` proves it on the generated requests and ladders, and on the two pre-#628 bodies.

Stage 1 and stage 2 are untouched: their requests, decks, records and thresholds keep the bytes and the cards they
ran with.

## The old shard maps no longer match

`evidence/` is the record of the 2026-12-10 submit, made with the decks this directory carried before #628: the
varactors on the PDK's stock card at −40/27 °C and on `svar_rd125.spice` (`tnom = 125`, `vj = 0.1`) at 125 °C. Its four
`batch-shards.json` files (`fingerprint`, and `units_sha256` per shard) were made for those requests and their deck
closures. All four decks have changed since, and the two 125 °C requests were renamed (`…-hot125-rd.json` →
`…-hot125.json`), so those maps describe nothing that can be submitted now.

- Do not `--resume` into `evidence/`. The command at the top submits fresh into `evidence-overlay/`.
- The reproduction commands in `retry-20261211/README.md` name the old requests and resume the old directory. The
  commands in this file replace them, including collection, which the retry page writes for its own paths; its
  grading and escalation procedure otherwise stands.

### Collecting what the current command writes

The tuning command above writes one report directory per request under `evidence-overlay/`, named after the request
file without `.json`. The stage-2 reports it is merged with keep their own names, and the two stages name the 125 °C
requests differently: stage 2's carry the `-rd` suffix (`request-stage2-rail<R>-hot125-rd`), stage 3's do not
(`request-stage3-rail<R>-hot125`). Once the four reports exist, run the commands below from
`sim/oscillator-core`. Keep this shell and its scratch directory for the ladders and final escalation report.

```bash
work=$(mktemp -d)
reports=()
for stage in 2 3; do
  if [[ $stage == 2 ]]; then grid=klt-sim/supply-stage2-post79/evidence; hot=hot125-rd
  else grid=klt-sim/supply-stage3/evidence-overlay; hot=hot125; fi
  for rail in 2.970 3.630; do
    for sweep in tneg40p27 "$hot"; do
      name="request-stage${stage}-rail${rail/./p}-$sweep"
      reports+=("$grid/$name/report.json:$name:47+nodeset:5-10:$rail")
    done
  done
done
python3 -I merge_fleet_units.py EMPTY "$work/units.csv" --expect 2700 "${reports[@]}"
python3 -I grade_fleet_grid.py "$work/units.csv" "$work/graded.csv"
```

The nominal baseline and the eight stage-2 ladder grades come from the December 6 closeout record, as in the retry
README; this merge has not been run, since no stage-3 units are measured yet.
- `evidence/` and `retry-20261211/` stay as they are.

## The card shift, and how the escalation comparison handles it

Stage 1 and stage 2 measured the older cards, so a stage-3 margin on the overlay is compared with a stage-1 margin on
another card. [`overlay-shift-probe/`](overlay-shift-probe/README.md) measured what the card alone moves: the same 54
points with both cards, on the fleet's own ngspice 47 build, reproducing the stage-2 fleet numbers exactly.

- **At −40 °C and 27 °C the two cards do not move this bench** (36 points: no printed digit of frequency or supply
  current differs, swing by at most 0.015 mV). The comparison is like for like there.
- **At 125 °C the overlay reads higher than the ruled card**: frequency by 36–53 MHz (0.96–1.26 %) and swing by
  12–23 mV; supply current and core power do not move. On row 7 at 2.970 V the swing minimum is 0.3804 / 0.3856 /
  0.3877 V (SLOW / TYP / FAST) against 0.3683 / 0.3735 / 0.3759 V on the ruled card: still under the 0.40 V floor.

`report_supply_stage2_fleet.sh --stage3` is unchanged: it still evaluates `s2_status` on the two margins as measured,
and no bound moves. The shift is handled at the 125 °C comparisons of rows 1 and 7 swing (on every probed point it
is the lower band edge and the swing floor that bind, so there it points the same way as an improvement):

1. Read each as printed.
2. Read it again with the stage-3 margin moved back by the probe's shift envelope for its rail (2.970 V: 51.5 MHz,
   18.1 mV; 3.630 V: 53.2 MHz, 23.3 mV), which is roughly the ruled-card reading of the same point.
3. If the two readings give the same status, that is the result. If they differ, report `ESCALATION_REQUIRED` and
   name the point card-shift-sensitive: the comparison cannot separate the rail's movement from the card's, and the
   point goes to the operator with the probe.

Row 4, and the stage-to-stage comparison of row 7 BVCEO compliance, stay `INSUFFICIENT` on this path. Row 8 is unaffected (shift ≤ 0.0003 mW).
**Row 6 carries the same caveat without a measured bound**: the probe ran the tuning bench, not the margin ladder, so
its 125 °C ladder comparisons are neither corrected nor bounded here.

The 18 stage-2 vertices are merged into the stage-3 grid as measured (DR-009 Decision 2: valid evidence, not re-run).
At 125 °C they are ruled-card numbers among overlay numbers, 36–53 MHz and 12–23 mV below what the overlay reads at
the same point, which is the conservative side of rows 1 and 7 at both rails. The grading record should say so.
Putting the whole 405-point grid on one card, and removing the card term from the 125 °C comparison itself, are
measurements for #595 to decide (the 18 vertices at 180 units; the nominal-rail 125 °C reference at 450), not part
of #628.

## Stage-3 margin ladders (row 6)

`../margin-decks/gen_decks.py --stage3` renders the 58 off-nominal ladders (the 33 stage-1 margin corners at both
rails, less the 8 measured in stage 2), and since #628 stages `svar_overlay.spice` and puts every temperature on it:
its `manifest.tsv` reads `overlay` throughout. Its decks pass the same `check_decks.py`.

Continue in the collection shell, using the same `$work` directory:

```bash
pin="$(cat ../../.github/klt-version)"
python3 -I klt-sim/margin-decks/gen_decks.py --stage3 --record-id dr009-stage3 \
  --decks "$work/ladders/decks" --requests "$work/ladders/requests"
(
  cd "$work/ladders/requests"
  uvx --from "klayout-tools==$pin" klt sim --batch-set request-margin-*.request.json --wait-for-capacity 600 \
    -o "$work/ladders/results" --format json > "$work/ladders.json"
)
./grade_margin_fleet.sh "$work/ladders/results" "$work/ladders/requests/manifest.tsv" \
  stage3 "$work/margin.csv" "$work/margin-summary.csv"
```

`gen_decks.py --stage3` writes 58 decks in 12 requests, each carrying `engine_version "47"`. At `0.10.10` such a
request dry-runs (`klt sim <request> --backend batch --dry-run --format json`) with `status: valid` and the pin listed
as deferred under `warnings[]`; at `0.9.2` the same dry run failed `engine_version_unmet`, and the retry
README's ladder block has no dry run.

After both grades finish, combine the eight stage-2 ladder grades with the stage-3 grades and compare the
off-nominal grid with the nominal closeout. The resulting `$work/escalation.csv` sits beside both inputs.

```bash
base=records/20261206-204103-682295e6-pvt-grid-closeout
awk 'FNR != 1 || NR == 1' "$base-stage2-margin-summary.csv" "$work/margin-summary.csv" \
  > "$work/all-margin-summary.csv"
./report_supply_stage2_fleet.sh --stage3 "$base-pvt-grid-graded.csv" "$base-margin-summary.csv" \
  "$work/graded.csv" "$work/all-margin-summary.csv" "$work/escalation.csv"
```

## Status: 2026-12-30, **367 of 2520 units measured, nothing graded**

[`attempt-20261230/`](attempt-20261230/README.md) holds the partial collection, the live shard maps and how to continue.
No row-6 ladder has been measured.

## History: 2026-12-10 submit, **0 of 2520 units measured** (pre-#628 decks)

The submit made **48 shards**: 46 launched and failed, and **2 never launched** (`klt-sim-7984b23f98cf`, request
`request-stage3-rail2p970-hot125-rd`; `klt-sim-a88a58943798`, request `request-stage3-rail3p630-tneg40p27`). Both stayed
`state: "submitted"` with no receipt after `batch_no_capacity` refusals (`evidence/submit.stderr:66`), so their 105 units
were never attempted; the other 46 shards carry 2415 units. The 46 launched shards took 4-1011 s from launch to failure
(median ~270 s; 12 of 46 inside 90 s, 22 over 300 s). Their receipts record only `state: "failed"`, no error code. The
cause was read directly by re-attaching three of them (one per request family except the 125 C, 2.970 V one:
`klt sim <request> --backend batch --attach <job>`), which returned

```
engine_version_unmet: request requires ngspice 47; the batch runner's report reported no ngspice version
```

For the other 43 launched shards the same cause is inferred, not observed (none of the seven shards of the unsampled
family was attached). The `engine_version: "47"` pin (required: the fleet's ngspice-47 cannot start this deck without the
ngspice-46 operating-point hint, see `../pvt-grid-hot125-rd/README.md`) fails closed when the runner reports no engine.
The batch-set summary calls the launched shards `not_launched` and exited 4 with `refused: 4` for all four requests. Filed as
[klayout-tools#9649](https://github.com/2AMLogic/klayout-tools/issues/9649). That submit ran nothing locally and the pin was not
relaxed. `evidence/` holds the submit log, the batch-set summary and the 46 failed receipts (job ids are in
them). The 2 unlaunched shards have no receipt; they appear only in `batch-shards.json`. The 2026-12-11 retry is in
`retry-20261211/`.

**What the three attachments were, and what they were not.** The line above is the 0.9.2 client's own diagnostic: it
read a report that carried no engine version. It is not a finding that the runner lacked ngspice 47. The upstream
diagnosis of the same three jobs, read at the 2026-12-26 pin bump (issue #635; upstream `docs/cli/sim.md`, "Reading
'the batch runner's report reported no ngspice version'"), inspected the jobs directly: each ran a `klayout-tools`
**0.9.2 client against a runner image carrying klt 0.10.0**, exited **87** with `batch_runner_version_mismatch` after
9, 13 and 18 seconds, and all three runner probes reported **ngspice 47**. A 0.9.2 client reads no image pointer and
has no pre-submit version or pin check (both first shipped in 0.10.0), so it launched every shard and the runner
refused each one. The 12 of 46 shards that failed inside 90 s fit that reading; the other durations are unexplained.
The three jobs are confirmed client/runner mismatch failures; for the other 43 the cause is inferred from them, and
the two `batch_no_capacity` refusals are a separate matter. At `0.10.10` the client reads the published runner before
any upload (above), so a skew is refused on the worker instead of after launch.

Still owed, all on the decks in this directory: the submit into a fresh output directory (the submission and host
placement decisions are #595 and #601; at `0.10.10` the published runner reads `match` with ngspice 47, so the runner
no longer blocks it), the stage-3 margin ladders, `grade_fleet_grid.py`, and the stage-3 escalation report
with the 125 °C reading above.
