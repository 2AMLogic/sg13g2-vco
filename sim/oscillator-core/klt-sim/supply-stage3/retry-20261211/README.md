# Stage-3 fleet retry, 2026-12-11

KLT 0.9.2 expanded the four requests into 48 shards (2,520 tuning units).
The final batch-set envelope records four refusals, zero submitted requests
and zero reports. The scratch output directory gained no receipts. Rows
1, 6, 7 and 8 still need stage-3 measurements. [Batch-set output](batch-set.json)

The retry used a copy of the original `evidence/` directory, including its
four shard maps, and the repository's checksum-pinned IHP-Open-PDK v0.3.0.
Each request kept its ngspice 47 pin. KLT reported `engine_version_unmet`
for all four. AWS STS independently reported that this worker lacked the
`batch-runner-submit` profile. With the documented keyless worker profile,
STS reported no credentials from its configured source. This attempt gives
no observation of the current fleet image or runner version.

## Reproduce on a batch submit worker

Run from `sim/oscillator-core` with the pinned KLT 0.9.2 client, the
SG13G2 PDK and the worker's batch configuration. Keep the original
checkpoints intact by running in a fresh copy. Each request resumes with
its original relative output path and shard size.

```bash
set -euo pipefail
core=$PWD
work=$(mktemp -d)
cp -R klt-sim/supply-stage3 "$work/grid"
(
  cd "$work/grid"
  klt sim --batch-set \
    request-stage3-rail2p970-tneg40p27.json request-stage3-rail2p970-hot125-rd.json \
    request-stage3-rail3p630-tneg40p27.json request-stage3-rail3p630-hot125-rd.json \
    --resume --wait-for-capacity 600 --max-units-per-job 55 -o evidence --format json \
    > "$work/tuning.json"
)
```

For row 6, cross the 33 stage-1 ladder corners with both off-nominal
rails. Stage 2 already measured eight of those 66 ladders. The generator
renders the other 58, including the typical 27 °C reference at each rail.
It uses the same nine rungs, nodeset and 125 °C varactor as stage 2.

```bash
python3 -I klt-sim/margin-decks/gen_decks.py --stage3 --record-id dr009-stage3 \
  --decks "$work/ladders/decks" --requests "$work/ladders/requests"
(
  cd "$work/ladders/requests"
  klt sim --batch-set request-margin-*.request.json --wait-for-capacity 600 \
    -o "$work/ladders/results" --format json > "$work/ladders.json"
)
./grade_margin_fleet.sh "$work/ladders/results" "$work/ladders/requests/manifest.tsv" \
  stage3 "$work/margin.csv" "$work/margin-summary.csv"
```

After collection, merge the newly measured tuning units with the 180
stage-2 units using their original reports. Supply the physical rail for
each report since `vct` is the swept control voltage. The two off-nominal
rails together must yield 2,700 distinct units. The nominal baseline and
the eight stage-2 ladder grades come from the December 6 closeout.

```bash
base="$core/records/20261206-204103-682295e6-pvt-grid-closeout"
reports=()
for stage in 2 3; do
  if [[ $stage == 2 ]]; then grid="$core/klt-sim/supply-stage2-post79/evidence"
  else grid="$work/grid/evidence"; fi
  for rail in 2.970 3.630; do
    for sweep in tneg40p27 hot125-rd; do
      name="request-stage${stage}-rail${rail/./p}-$sweep"
      reports+=("$grid/$name/report.json:$name:47+nodeset:5-10:$rail")
    done
  done
done
python3 -I merge_fleet_units.py EMPTY "$work/units.csv" --expect 2700 "${reports[@]}"
python3 -I grade_fleet_grid.py "$work/units.csv" "$work/graded.csv"
awk 'FNR != 1 || NR == 1' "$base-stage2-margin-summary.csv" "$work/margin-summary.csv" \
  > "$work/all-margin-summary.csv"
./report_supply_stage2_fleet.sh --stage3 "$base-pvt-grid-graded.csv" "$base-margin-summary.csv" \
  "$work/graded.csv" "$work/all-margin-summary.csv" "$work/escalation.csv"
```

The comparison uses `s2_status` for each measured row and keeps row 4
and row-7 BVCEO as `INSUFFICIENT` on this bench. Preserve the returned
reports, receipts, ladder traces and generated grades under a fresh record ID.
