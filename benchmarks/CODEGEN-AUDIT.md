# Production code generation and native library inputs

The audit uses the exact V1.0.0 release and the measured C and Clyth executables from the eight-language collection run. Rebuilding Clyth reproduced the executable byte for byte. The new C control has identical loadable sections, addresses and contents. Its differing ELF sections are the debug sections and string table listed in the receipt. Disassembly was taken from the original timed binaries. No benchmark source, production compiler, or standard-library implementation was changed for this investigation.

## Fixed-needle search

At 16,384 queries the historical fixed-needle result was 10.59 ns/op for Clyth and 0.56 for C. The four-byte haystacks and two-byte needle are constants in both programs. The C control keeps the two haystacks in an inline array of known extent. Clang emits three immediate 16-bit comparisons against 0x7800 at offsets 0, 1 and 2. Embedded NUL is an ordinary byte in all three comparisons.

In Clyth the indexed access goes through the string array and yields a native counted-string descriptor. The optimized LLVM still masks the descriptor pointer, loads the length, tests lengths below 2 and 17 and retains a call to the general tail search for the short input. The tail can reach memchr. After each search the caller also tests the ownership tag and branches to a possible free. Finding a free on that branch does not establish a free on every iteration. The general matcher and descriptor lifecycle survive precisely where C has constant byte comparisons. For the separate variable-length counted-search workload Clyth measured 13.47 ns/op and C measured 98.05. The fixed-needle result should not be used to predict general search throughput.

## Present-key scalar Map replacement

At 16,384 entries Clyth measured 4.95 ns/op, native CC 3.97, and C++ unordered_map 1.99. In Clyth's optimized LLVM the timed loop loads the Map descriptor, calls the concrete int32 bucket placement function and branches on its success result. Inside that function the hash mixing is specialized to native integer multiplies. It reads the home tag and checks the hash fragment and key, follows the collision chain when necessary, and stores the replacement on a match. The allocation and rehash path remains reachable for insertion. Its presence in the function does not imply it runs on the prepopulated replacement workload. The timed C loop contains CC's hashing and probing inline. C hashes sizeof(int) bytes, while the Clyth specialization first extends the integer and uses its own mixing sequence. Thus the two implementations can also have different bucket placements and collision histories. C++ uses a different table and hash policy.

The surviving out-of-line placement and success branch are concrete additional work. The measurements do not partition the entire 0.98 ns/op Clyth–CC difference among call overhead, hashing and table layout. No counterfactual timing or production change was used to assign a numerical contribution.

## Native packaging

The public CLI compiled a program exercising Vector, List, Map, Set and string. Its application link took program.ll, the SDK platform.o and standard.o. Replaying that link with verbose linker output reproduced the same executable. The sealed bootstrap C translation for standard.o had precisely production.c, platform.h and rapidhash.h as permitted native source/header inputs. The object digest matched the qualified bootstrap receipt. The application successfully executed each of the five checks.

The collection and string implementations are Clyth source embedded in the compiler. CC, STC and M*LIB C reference implementations are outside this production dependency graph. RapidHash has an expressly retained C header for native hash adapters. The native platform ABI, musl, and compiler support also participate. Generated license notices cover applicable upstream material even where an upstream C object is absent. The repository retains its [component provenance](../THIRD_PARTY_PROVENANCE.md) and [full notice registry](../ExternalLicenses.json).

From the repository root:

    python3 -B tests/release/check-native-containers.py --out .build/http-portfolio/packaging
    python3 -B benchmarks/harness/codegen_audit.py --out .build/http-portfolio/codegen

The first command writes the public driver trace, verbose native link, normalized inputs and hashes. The second verifies the measured executables, emits optimized LLVM and assembly and saves the instruction excerpts and ELF section comparison.
