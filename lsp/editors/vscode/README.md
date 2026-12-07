# VS Code

Install the prebuilt `lsp/dist/vscode-clyth-lsp.VSIX` from **Extensions → … → Install from VSIX...** or with:

```sh
code --install-extension vscode-clyth-lsp.VSIX
```

The VSIX contains the Clyth syntax grammar and prebuilt `clyth-lsp` servers for Linux, macOS, and Windows on the supported architectures. No `npm install` or separate LSP installation is required.

`clyth.lsp.path` remains available as an optional override for development builds.

The extension consumes `clyth-lsp` semantic tokens so callable type declarations such as `bool(Request, Response)[] filters` are visually distinct from calls and constructors. Unquoted module imports and quoted source-file imports are also tokenized separately.


## Visual identifier segmentation

Clyth's VS Code integration can show GUI-only readability separators inside camelCase/PascalCase identifiers using standard inlay hints. For example, source text `parseHTTP2Response` may be rendered as `parse-HTTP2-Response`. The hyphens are not written to the source file and do not affect copy, rename, diagnostics, or compilation.

Settings:

- `clyth.identifierSegmentation.enabled` (default: `true`)
- `clyth.identifierSegmentation.separator` (default: `-`, alternatives: `·` or space)

VS Code renders inlay hints using its normal muted hint styling, making the separators visually distinct from real source text. Global VS Code inlay-hint settings may still disable their display.
