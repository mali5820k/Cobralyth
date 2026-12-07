# Build infrastructure

Run `./build_bootstrapped_binary.sh` at the repository root. It builds the Go
seed offline and validates three native compiler generations. The stage receipts
are under `.build/clean-bootstrap/`. Use `dist/clythc` for application builds.

The native tools in this directory are shared by the bootstrap and final
distribution. `resolve-zig.sh` resolves the pinned SDK. `zig-c.sh` and
`zig-c++.sh` select the musl target and native optimization settings.
`audit_no_gnu_abi.sh` checks ELF dependencies before publication.

The previous compiler build and regression drivers are in
`historical/pre-clean/tools-source.tar.gz`. Module and LSP utilities
are separate from the compiler bootstrap.

## Independent official package releases

Use `package-registry.py` to create the verified offline mirror and `stage-official-packages.py` to prepare the independently versioned source repositories and GitHub release assets. Run both with the installed clythp. The default preparation leaves the registry owner unset. Exact commands, relocatable lock examples, supplemental inputs and compatibility details are in [the offline registry guide](../ecosystem/clythp/OFFLINE-REGISTRY.md).
