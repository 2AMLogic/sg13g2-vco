# Archived nominal substrate-tank batch verification (issues #515, #457)

Single live batch-fleet verification of the archived nominal `bn-sub__tt_v1.5`
substrate-tank request using the worker's installed `klt` client, supplying the
verification gate required by #457 before changing `run_tank_ab.sh`'s default
client.

- **Run ID**: `20261202-235341-4a2a5c57-69bb3efd-nominal-klt-check` (base ID
  reserved via `reserve_record_id` in `sim/lib.sh`)
- **Commit**: `4a2a5c57`
- **Source deck & request**: copied byte-for-byte from
  `sim/bn-substrate-tank/records/20261023-185723-940760a-5e2155d9/decks/`
  - `bn-sub__tt_v1.5.spice` SHA-256: `bb28202ea3b9af21161f0b79156a3503040271781776f2ff6f66413d3b1d6728`
  - `bn-sub__tt_v1.5.request.json` SHA-256: `01c1d36fa44871098553fc8bc072ac98e6437348c4d498ce17343ea2304d11be`
- **Client `klt --version`**: `klt 0.9.3.dev7133+g376c6b345520`
- **Runner `runner_klt_version`**: `0.9.0` (`runner_compatibility: match`,
  `ngspice 47`, Spot `c7i.4xlarge`, `us-east-1c`)
- **Command**: `KLT_SIM_BACKEND=batch klt sim request.json --backend batch --wait-for-capacity 600 --format json -o out`
  (run from `sim/build/bn-substrate-tank/20261202-235341-4a2a5c57-69bb3efd-nominal-klt-check/`;
  raw `out/` stays outside git)
- **Fleet `job_id`**: `klt-sim-fe3cebb60d22` (`state: done`, `exit_code: 0`,
  `elapsed_seconds: 13`)
- **Report**: `reports/bn-sub__tt_v1.5.json` (`schema_version: 3`, `status: pass`)
- **Strict reduction**: `python3 -I sim/bn-substrate-tank/analyze.py <record> --strict`
  exited `0`
- **Coverage (`tank-ab-coverage.csv`)**: 9/9 requested `(process, temperature_c)`
  pairs accounted for exactly once — `ok=9`, `NO-VALUE=0`, `NO-REPORT=0`,
  `MISSING-CORNER=0`, `DUPLICATE-CORNER=0`, `UNEXPECTED-CORNER=0`, `INVALID=0`

| MIM corner | T (°C) | Outcome | f0 (GHz) | Zpk (ohm) | Q (phase ±45°) |
|---|---|---|---|---|---|
| `cap_typ` | -40 | `ok` | 4.31410 | 2594.98 | 11.396 |
| `cap_typ` | 27 | `ok` | 4.26833 | 2269.39 | 9.997 |
| `cap_typ` | 125 | `ok` | 4.30870 | 2064.62 | 8.936 |
| `cap_bcs` | -40 | `ok` | 4.34089 | 2598.67 | 11.343 |
| `cap_bcs` | 27 | `ok` | 4.29445 | 2274.33 | 9.959 |
| `cap_bcs` | 125 | `ok` | 4.33578 | 2071.91 | 8.913 |
| `cap_wcs` | -40 | `ok` | 4.28781 | 2591.06 | 11.449 |
| `cap_wcs` | 27 | `ok` | 4.24268 | 2264.30 | 10.034 |
| `cap_wcs` | 125 | `ok` | 4.28212 | 2057.25 | 8.958 |
