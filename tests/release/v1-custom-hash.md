# Grouped Map and Set custom-hash placement

The historical insertion workload uses 16,384 distinct record keys. Its public hash is integer division of the key by 16, so each of 1,024 distinct hash values has exactly 16 keys. Keys are permuted and the table is reserved before the timer starts. Every inserted value is retrieved and checked afterward. This differs from making *all* keys return the same hash.

## Where the regression entered

The November 28 warm observations for the 72561301 release were 109.37, 109.50 and 110.10 ns/insertion. Their immutable run IDs begin with 845c7c83, e44ce080 and a55a4e79 respectively. Their archived Clyth application has SHA-256 a0e93c0c084579ab6bf9322c860e3b1f4feb4f65fa46f26596b7eb3a50d94993. The original CC/Verstable table masked the low bits of the hash for placement. The first grouped implementation used the high bits to select its starting group. Every one of these 1,024 values consequently started in group zero. A correct final size or checksum alone could not detect the change in probing cost.

The new SDK retains grouped storage and spreads opaque record hashes before selecting the home group and the fingerprint. An upper-to-lower xor shift, multiplication by an odd unsigned word, and a final upper-to-lower xor shift form a permutation of the 64-bit domain. The private hash retains every distinction made by the original callback. Equal hashes still require key comparisons. The implementation calls the public hash once per query, preserves the public hash value and uses the cached word when moving a row. Integer and string key paths and compiler-proven key projections keep their existing implementations. This table-private operation is original Clyth code. The CC-derived row and ownership operations and Boost.Unordered-derived group probing retain their original notices.

## Targeted native measurements

All numbers below are medians in ns per insertion unless specified otherwise. The archived workload used 8 interleaved blocks and discarded 4 warmup iterations from each fresh process, retaining all 8 timed iterations thereafter. Each lane compiled the same archived source with its own original SDK. All processes used CPU 2. Source, IR and executable hashes, per-block observations and exact SDK identities are in [the measurement record](v1-custom-hash-measurements.json.gz).

| SDK | Warm ns/insertion |
|---|---:|
| Historically measured CC, 72561301 | 114.45 |
| Last pre-grouped CC, f6999e3f | 112.45 |
| First grouped, 287e0735 | 1,091.29 |
| Previous production, a8108d5e | 1,102.37 |
| Corrected production, 0829b84a | 20.81 |

The current maintained benchmark produces a different application binary. A second comparison used 11 interleaved blocks, 4 warmups and 12 retained observations per process. On that binary the same collision operation measured **981.65 → 15.76 ns/insertion**. Ordinary integer Map replacement measured 1.4725 → 1.4727 ns, and integer Set miss measured 1.1616 → 1.1609 ns. An application containing only ordinary-key operations generated a byte-identical executable with both SDKs. The archived mixed-workload executable's ordinary microbenchmarks did vary, with replacement at 1.92 → 1.58 ns and Set miss at 1.40 → 1.67 ns. These differences did not reproduce on the current workload. Raw observations and identities are in [the confirmation record](v1-custom-hash-controls.json.gz). These are targeted qualification runs. Official historical campaign records are unchanged.

| Supplied hash distribution | Map previous | Map corrected | Set previous | Set corrected |
|---|---:|---:|---:|---:|
| Dense low bits | 251.14 | 6.18 | 239.82 | 5.45 |
| Upper 32 bits only | 2,064.51 | 6.16 | 2,055.52 | 5.41 |
| Identical for every key | 268.24 | 258.32 | 248.30 | 251.59 |
| Sixteen keys per hash | 276.46 | 17.32 | 265.11 | 16.05 |
| Sparse stride 4,099 | 259.72 | 6.39 | 243.41 | 5.68 |
| Full-width pseudorandom | 7.06 | 6.31 | 5.68 | 5.45 |
| Descending from unsigned maximum | 248.29 | 6.13 | 245.11 | 5.41 |

These distribution controls timed 4,096 insertions, or 512 in the identical-hash case, into independently reserved containers. Keys were visited in a fixed permutation. Every value and membership result was checked after timing. Inputs, destruction, and reserve were outside the measured interval. No previous official results on exactly these distribution controls were located. A permutation cannot separate identical hashes. A user-defined hash that returns the same word for every key retains worst-case linear search and quadratic construction.

## Qualification and reproduction

The conformance fixture checks equality, embedded-NUL string values, independent Map/Set copies, replacement, erasure, reserve, rehash and observable hash callback counts. Both full bootstrap runs also exercised existing fail-on-allocation cases for table copies and relocation, allocator interoperability and native ABI checks. The sealed source-only run used 734 inputs and reproduced the selected Stage 2/3 executables and IR byte-for-byte. [Production qualification](v1-custom-hash.json) · [Sealed build](v1-custom-hash-source-only.json) · [Native link replay](v1-custom-hash-native-audit.json.gz)

From the compiler repository, with the qualified previous SDK installed at the supplied path, run:

```sh
python3 -B scripts/verify-release.py
python3 -B tests/release/check-record-hash.py \
  --baseline /path/to/previous-sdk/bin/clythc --candidate ./dist/clythc \
  --cpu 2 --out .build/custom-hash-comparison
```

Add `--historical-sdks /path/to/archived/dist/releases` to include the three historical SDKs named in the release receipts. The distribution and current SDK comparisons run independently of that directory. Use an available CPU on your machine.
