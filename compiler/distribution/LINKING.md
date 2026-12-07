# Native modules and ThinLTO in Clyth V1.0.0

The shipped Linux SDK produces optimized native objects and statically linked musl applications. The installed package driver coordinates source builds using the lock. Compiler checks, LLVM generation and native object production are identical to a manual build with the same module bindings.

## Production pipeline

1. The public driver gives the self-hosted frontend the application source and the bound module interfaces. Kite checks types, effects, lifetimes and ownership, specializes applicable operations, and lowers Core IR to LLVM IR.
2. For a separately built module, the pinned Zig/LLVM toolchain compiles that unit to target machine code. A deterministic `.cmod` archive carries the original interface, the native object, ABI identity and dependency digests. Original license notices travel beside the module.
3. The ordinary application link takes the application's LLVM IR, the bound native module objects, the SDK platform and standard-library objects, and the allocator object. The toolchain supplies musl and its target support. Prebuilt machine code remains opaque to LLVM's intermodule inliner. Ordinary optimization within individual units still applies.

## ThinLTO experiment on Linux x86-64

The experimental strategy changes the backend after Kite has emitted LLVM. It rebuilds eligible source units as compatible LLVM bitcode and presents them to the application's final link. LLVM indexes the participating units, imports selected function bodies, and optimizes their code before native linking. Source repositories and package versions can remain independent. Cross-package imports require the definitions as bitcode at the same final link. A prebuilt native module alone cannot participate in this step.

The qualification harness re-emits each participating module's LLVM, checks that it can reproduce the sealed native object, and derives bitcode from the same IR. The application's LLVM can then participate alongside those packages. Standard-library code present in the generated IR is eligible. The precompiled standard and platform objects, mimalloc, musl and other native objects retain ordinary linker boundaries. The experiment needed no change to Kite, the language, or the allocator. The production driver explicitly selects the native strategy. A supported opt-in format would need bitcode/toolchain identities, provenance and audit rules for mixed native and bitcode inputs.

On the qualification machine, six paired samples gave ThinLTO/production execution-time ratios of 0.66–0.75 for three CPU graphics workloads, 0.94 for a CDB trace scan and 1.00 for SHA-256. Three warm-cache relinks of five applications took 1.32–1.48 s with ThinLTO and 0.035–0.037 s with the native strategy. The clock for those measurements starts after the same frontend IR is available.

The security gate rules out a general release default. An experimental RSA private operation still returned correct results under ThinLTO, but its final machine code contained a branch whose direction depended on a private digit. The ordinary build of the same test retained the masked selection. Secure erasure passed separate checks, including observed cleanup at injected allocation failures. Mathematical test vectors and successful compiler bootstrap alone cannot qualify the secret-handling properties of a new code-generation strategy.

ThinLTO remains an isolated research configuration. An explicit opaque native boundary for qualified cryptographic code would require separate validation before mixed-mode distribution. The ordinary SDK HTTPS client retains its qualified OpenSSL transport.
