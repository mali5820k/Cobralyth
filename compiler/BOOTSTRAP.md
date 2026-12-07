# Bootstrap dependency contract

| Output | Producer | Project inputs available to the producer |
|---|---|---|
| Go seed | Local Go compiler, CGO disabled, offline | Allowlisted Go files, go.mod and the embedded foreign-effects table |
| Stage 1 LLVM | Go seed | Checked digest of the bootstrap Clyth prelude, canonical self-hosted source via stdin |
| Native platform object | Pinned Zig/musl | Native adapter and header, trusted ABI table and production prelude **source bytes** |
| Stage 1 executable | Pinned Zig/musl | Fresh Stage 1 LLVM and platform object |
| Production library object | Pinned Zig/musl, after Stage 1 has linked | Production platform source, ABI header, pinned RapidHash header |
| Stage 2 | Stage 1 public CLI | Canonical Clyth source set, embedded production prelude, native platform, standard-library and allocator objects, and SDK |
| Stage 3 | Stage 2 public CLI | Same inputs in the same order |

The platform object references the Clyth capacity policy. Its definition comes
from the LLVM produced in the same stage. It never comes from a previous
Clyth-generated library. A Linux Landlock policy enforces the seed and first
native link boundaries. New seed source inputs require an explicit allowlist
change. The root build checks a substituted prelude and attempts to open
forbidden future-stage inputs.

Run `./build_bootstrapped_binary.sh --verify-source-only` to test the complete
dependency chain from a fresh checkout. It copies the enumerated source inputs,
licenses and pinned SDK archive into a project-local directory and runs the
normal build there. The checkout starts without `dist/`, compiler history or
build caches. Landlock also denies access to the original workspace during
the build. The test records its input manifest, generation hashes, LLVM and
validation receipt under `.build/clean-bootstrap/source-only-*/`. When a
release already exists, the test also requires the same release identity.

The public entrypoint invokes the native Clyth frontend and the pinned Zig
driver. `sources.txt` describes one module's ordered source files. Installed
built-ins are embedded in the native frontend. A packaged application needs
its own executable only. Compiler distributions retain their native objects
and a content-addressed SDK shared by releases inside `dist/`.

Production Linux programs use the static mimalloc object built from the pinned v3.7.1 sources after Stage 1. The public linker includes it once in final executables. Modules carry ordinary allocator references resolved by that final link. The seed and Stage 1 can build without this object.

The generation gate requires byte-identical canonical LLVM and ELF executables from Stage 2 and Stage 3. Publication verifies the installed layout and its package identity against `compiler/production-release.txt` before switching the public launcher. The production pin covers the driver, native frontend, native objects, SDK, licensing files and wrappers.

See `stdlib/README.md` for the implemented library surface. Archived
compiler tests and H2O measurements belong to the historical implementation.

Production ownership fixtures run on both self-hosted generations. The public
distribution gate also builds a native library, links a client and a transitive
client, checks the client's LLVM declaration, and rejects expired borrows and
incompatible module revisions. See [compiler conformance](CONFORMANCE.md) for
the CLI workflow and the scope of these gates.

`--development` (also accepted as `--validate-only`) performs the generation, native execution, module and
relocation gates and returns the release-specific public CLI. It leaves the
existing `dist/clythc` selection in place. The build retires the stage-generation
CLI cache after Stage 3 and the reference-linker caches after their last use,
before the relocated compiler builds its isolated test programs.
