# Implementation provenance

The native Q16.16 implementation in [math.clyth](src/math.clyth) adapts [libfixmath at eb9220c57e477e822357e28f86c909f381a5e751](https://github.com/PetteriAimonen/libfixmath/tree/eb9220c57e477e822357e28f86c909f381a5e751). The [MIT notice](licenses/libfixmath.txt) is included verbatim.

libfixmath is Copyright (c) 2011-2021 Flatmush <Flatmush@gmail.com>,
Petteri Aimonen <Petteri.Aimonen@gmail.com>, & libfixmath AUTHORS

| Reference under libfixmath/ | Clyth implementation and changes |
|---|---|
| fix16.c | Rounded multiplication and division use widened integer operands and checked results. |
| fix16_sqrt.c | Restoring square root with a single widened pass. |
| fix16_trig.c | Angle reduction, folding, sine series and cosine. Tangent uses checked division. |
| fix16_exp.c | Range reduction, exponential series and logarithm iteration. No shared cache. |

Math errors raise named exceptions. The port leaves out alternate precision modes and the C ABI. Only the differential test builds reference C files. Decimal formatting, statistics, dot product, pivoted elimination, centered differences, composite Simpson integration and RK4 are original Clyth implementations of standard methods.

## Binary64

The addition path in `src/binary64.clyth` adapts Zig 0.16.0's `lib/compiler_rt/addf3.zig` from the SDK (SHA-256 `21c91cf72cb255e6ec7c41e257682669ffb213cf4a704dafdb1ea34ad96598b6`, [MIT](licenses/zig.txt)). Zig credits LLVM compiler-rt [fp_add_impl.inc](https://github.com/llvm/llvm-project/blob/02d85149a05cb1f6dc49f0ba7a2ceca53718ae17/compiler-rt/lib/builtins/fp_add_impl.inc) at `02d85149a05cb1f6dc49f0ba7a2ceca53718ae17` ([Apache 2.0 with LLVM exception](licenses/llvm.txt)). Clyth uses explicit integer words, shared rounding and canonical NaNs. Subtraction uses addition. Multiplication, division, square root, conversions, formatting and numerical helpers are Clyth implementations. Python provides a test oracle only.
