# Native ABI support

`seed-platform.c` and `platform.h` define the pinned native interface used by the seed and self-hosted frontend. `platform.c` supplies the production native interfaces embedded into linked programs where required. Stage 1 links before the production native object is built. The compiler projects destruction into native code. No ownership registry or borrower runtime is linked by default.
