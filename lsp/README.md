# Clyth editor and LSP support

Clyth uses one Go `clyth-lsp` implementation across supported editors. Editor-specific integration lives under `lsp/editors/`; release-ready packages are generated under `dist/lsp/`.

```text
Cobralyth/
├── lsp/server/                  # Go stdio LSP server
├── lsp/editors/                 # integration source
│   ├── vscode/
│   ├── notepadpp/
│   ├── vim/
│   ├── neovim/
│   └── fresh/
└── dist/lsp/                    # generated installable artifacts
    ├── fresh-clyth-lsp.tar.gz
    ├── vscode-clyth-lsp.VSIX
    ├── vim-clyth-lsp.tar.gz
    └── nvim-clyth-lsp.tar.gz
```

Build all editor packages with:

```sh
./scripts/package-lsp.sh
```

The VS Code VSIX is self-contained: it includes the extension code and prebuilt `clyth-lsp` binaries and does **not** require an end user to run `npm install`, install Node packages, or separately configure the server path.

The Fresh/Vim/Neovim archives contain their editor integration, prebuilt Linux/macOS LSP binaries, and an `install.sh` helper. Extract the archive and run `./install.sh`.

The Windows zip contains the stdio server for use with a compatible editor client. Notepad++ requires a separately installed client plugin.

## Architectural direction

Start the v1.1.0 server with `clyth lsp` or `clyth-lsp`. The server prefers its sibling compiler and falls back to `clythc` on `PATH`. Set `CLYTH_LSP_COMPILER` to an absolute compiler path to override that choice.

Complete `import clyth-` to see bundled modules. External suggestions come from the active local installation. After changing a project lock, run `clyth sync clyth.lock` to bring it up to date. Completion reads local declarations from the ordered source lists. It can suggest methods on explicitly typed variables. The compiler checks the actual types and borrow lifetimes. Hover on `view` to check the module or project assignment mode. The server negotiates the diagnostics schema using `--metadata`. It sends unsaved buffers to the same compiler `check` entrypoint used at the terminal, respecting the enclosing project's ordered `sources.txt`. Supply external bindings as `initializationOptions.compilerModules`, a list of `name=/absolute/path/name.cmod` strings. Structural diagnostics and the editor's symbol index are available with older SDKs. Ownership errors include related source locations. The independent-copy code action explains its effect and is offered only after recompiling the proposed edit.

## Licensing

Clyth LSP/editor support is distributed under the repository's MIT license. A copy of `LICENSE` is kept in the LSP root, language-server source directory, and each editor integration source directory. Generated editor artifacts also contain the MIT license and integration-specific `THIRD_PARTY_NOTICES.md` files.

The Go language server itself has no third-party Go module dependencies. Vim and Notepad++ integrations rely on separately installed MIT-licensed LSP client plugins; see `THIRD_PARTY_NOTICES.md` for details.

## Working in an editor

Open a directory containing the application's ordered `sources.txt`. The server overlays unsaved buffers when checking that project. A diagnostic points to the same primary range shown at the terminal. Follow the related locations to see the owner, the borrow, and the operation that invalidated it. Suggested edits explain changes to ownership or value semantics and carry the open document's version.

Completion, hover, signature help, navigation and references use the editor's symbol index. Coverage depends on the indexed declarations and the current buffer's syntax. Syntax coloring alone cannot establish that a program compiles. For offline external modules, build a local archive and supply its binding in the initialization options above.

Read the [diagnostic guide](../compiler/DIAGNOSTICS.md) for error codes, terminal indentation, warning configuration and opt-in Kite remarks.
