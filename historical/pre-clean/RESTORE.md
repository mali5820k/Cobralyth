# Historical compiler recovery

Run `sha256sum -c compiler/history/pre-clean/SHA256SUMS` at the repository root.
The Go and Clyth archives contain paths relative to that root. Unpack the four top-level
source archives into a separate checkout of this repository to restore the
previous layout. The tools archive includes the former root README and driver
instructions. Follow its restored `scripts/README.md`. Keep the original pinned
Zig SDK, module sources, native runtime sources and licensing files available
in that checkout. Historical checks that need binary inputs identify their
paths in the saved receipts.

The last Clyth receipt and compiler tests are in `evidence/`. The associated
source checkpoint is `.build/kite-rewrite/amendment1-native/source-checkpoint.tar.gz`.
Earlier Go recovery lineage is indexed in `.build/go-seed-archive/`. The
promoted binary and runtime in `dist/clyth/` belong to that historical chain.

The source-only recovery archives under `recovery/` preserve the pre-structural Go seed and final historical Clyth checkpoint. Use the checksums before restoring.
