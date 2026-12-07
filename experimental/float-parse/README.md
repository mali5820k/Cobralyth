# Counted decimal conversion on Clyth's musl target

For an already delimited finite decimal token, the pinned ffc.h implementation converted to binary32 or binary64 in 28–29 ns on this machine. Musl `strtof` and `strtod` took 378–384 ns under the same release configuration. This is a usable option for a future explicit numeric conversion API. The current native Clyth JSON implementation stores exact numeric lexemes and performs no such conversion.

| Precision | Input seed | ffc ns/token | musl ns/token | Paired ffc/musl |
|---|---:|---:|---:|---:|
| binary32 | 173 | 29.09 | 384.01 | 0.0757 |
| binary32 | 541 | 29.29 | 381.39 | 0.0767 |
| binary64 | 173 | 27.81 | 380.69 | 0.0732 |
| binary64 | 541 | 27.69 | 377.54 | 0.0733 |

Each corpus contained 8,192 signed decimal tokens with 1–32 significand digits and optional exponents from −24 to +24. Both providers received the same prebuilt, NUL-terminated buffer for each token. ffc used its known length and musl used its normal C string API. All lanes checked the end pointer and accumulated an observable checksum over the resulting IEEE bits. Eight interleaved blocks per seed ran on CPU 0. Each fresh process recorded one warm scan and five measured scans. Timings exclude reading and allocating the corpus and include conversion, end-pointer verification, and checksum. The full-token, finite, representable, round-to-nearest workload isolates conversion while preserving each implementation's normal optimizations. Parsing JSON syntax or formatting numbers would be a separate measurement. [Raw observations and summaries](../../benchmarks/results/experimental-providers/float-parse-20261128/timing.json)

## Correctness and contracts

An independent integer/rational oracle rounded 16,479 inputs directly to binary32 and binary64, including signed zero, ties-to-even, normal/subnormal transitions, overflow and underflow. ffc matched every expected bit pattern and consumed each full input. For the two negative inputs at one-half and one-quarter of the minimum subnormal in each format, the tested pinned musl binary produced positive zero while the oracle and ffc produced negative zero. The complete inputs, expected bits and observed bits are in the receipt. [Correctness and contract observations](../../benchmarks/results/experimental-providers/float-parse-20261128/correctness.json)

The default ffc counted API rejects a leading plus or space, finishes at the first unconsumed byte, and reports its own status. Musl accepts a leading plus and space, parses hexadecimal floats, reports range errors through `errno`, and changes rounding with the floating-point environment. For example, with rounding toward zero, musl produced binary64 `3fb9999999999999` for `0.1`, while ffc produced the nearest value `3fb999999999999a`. Changing only the parsing call would therefore change the semantics of a libc-compatible API.

The qualified public Clyth compiler built the unchanged native JSON application. It round-tripped a 340-byte document containing signed zero, trailing decimal zeros, very large and small exponents, and a 300-digit integer byte for byte. It rejected a leading zero, a trailing decimal point, NaN, an embedded NUL in a number, and a malformed exponent. Its emitted LLVM had zero references to the four measured conversion functions. An eager conversion in the JSON reader would introduce new work and discard lexeme information. [Public CLI execution results](../../benchmarks/results/experimental-providers/float-parse-20261128/json-semantics.json)

## Source and reproduction

The vendored header is unmodified upstream C, outside the production dependency graph. The original fast_float authors are Daniel Lemire and João Paulo Magalhaes, and Koleman Nix wrote the C port. The upstream header lists additional contributors. Upstream permits MIT, Apache-2.0 or BSL-1.0. The unmodified header, authors, contributors and complete license texts accompany this experiment. The benchmark client and exact integer oracle are independently written Clyth project research code. [Pinned ffc.h source](https://github.com/kolemannix/ffc.h/tree/7e85c6d11a0289d5eead7c1404de8203c52f8cf8) · [Included source and notices](../../third-party/experimental/ffc/)

From the repository root, with the pinned Zig toolchain installed:

```sh
python3 -B experimental/float-parse/study.py check
python3 -B experimental/float-parse/study.py time --cpu 0
```

The first command builds a static musl executable, checks its ABI and generates the experiment's third-party notices. The second writes samples under `.build/final-fundamentals/float-parse`. Neither command rebuilds or promotes Clyth.
