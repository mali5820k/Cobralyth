# clyth-lsp

`clyth-lsp` is Clyth's editor-independent Language Server Protocol process. It communicates over stdio and remains a separate Go binary so the editor tooling can run on Linux, macOS and Windows while the V1 compiler itself remains Linux-focused.

## Current Phase 3 capabilities

- full-document synchronization;
- workspace indexing of `.clyth` sources;
- delimiter/string/comment diagnostics;
- missing source-file/module import diagnostics;
- transitive import-aware completion and definition lookup;
- cross-file hover and signature help for visible declarations;
- references, rename, document symbols and workspace symbols;
- semantic tokens for callable types, module namespaces, quoted imports, user types/type parameters, constructors and functions;
- GUI-only identifier segmentation through LSP inlay hints, e.g. `parseHTTP2Response` may display as `parse-HTTP2-Response` without changing source text;
- V1 concurrency/file-I/O standard-library metadata;
- explicit labeling where the normative V1 concurrency API is ahead of the current runtime wrapper implementation.

Build:

```sh
go build -o ../../../dist/bin/clyth-lsp ./cmd/clyth-lsp
```

The editor packages under `../editors/` expect `clyth-lsp` to be available on `PATH` unless their local README says otherwise.

For installed modules, the server reads each importing package's exact dependencies and `ImportBindings` from its project metadata. It uses the project's default target or the host architecture. Editors may override the target and libraries through `initializationOptions.build` with `target`, `clib`, and `cxxLib`. Definitions and hover can open installed sources, and rename leaves installed packages untouched.

The current index/parser is intentionally lightweight and Go-native. Phase 3 is tightening project/module behavior and diagnostics before any future native-Clyth rewrite is considered.


## Identifier segmentation

The server supports LSP inlay hints that visually segment camelCase and PascalCase identifiers. The default separator is a subtle hyphen, so `getAuthenticatedUserSessionMetadata` can be presented as `get-Authenticated-User-Session-Metadata`. The hints are presentation-only: they are not part of the document, are not copied, and do not participate in rename, diagnostics, source positions, or compilation. Acronym and numeric runs are kept together (`parseHTTP2Response` -> `parse-HTTP2-Response`, `loadUTF8File` -> `load-UTF8-File`). Strings, comments, and existing snake_case identifiers are ignored.

Clients may configure the server through `initializationOptions.identifierSegmentation` or `workspace/didChangeConfiguration` using `enabled` and `separator` (`-`, `·`, or a space).
