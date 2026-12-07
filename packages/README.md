# Explicit module bindings

The maintained V1.0.0 sources live in [native packages](native/README.md). Build a module using `dist/clythc build-module packages/native/filesystem/paths.clyth --name fs -o .build/fs.cmod`. Pass the resulting artifact to a client with `--module fs=.build/fs.cmod`. The compiler-owned prelude lives separately under `stdlib/`. The older `module-src/runtime` tree also preserves translation references, including the frozen H2O sources.
