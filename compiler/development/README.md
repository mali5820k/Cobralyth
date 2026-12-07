# Development SDK

Both SDKs build the same canonical self-hosted Clyth source, compiler-owned prelude and pthread adapter. The separate development launcher identifies its build in the version banner. The public compiler is selected only by the pinned production build.

```sh
./build_bootstrapped_binary.sh --development
./build_bootstrapped_binary.sh --verify-development-source-only
cli="$PWD/dist/releases/$(cat compiler/development/release.txt)/bin/clythc"
"$cli" --metadata
python3 -B scripts/verify-release.py --development
```

The release receipt identifies the two packages and their predecessors. [Qualification](../../tests/release/v1-language-qualification.json) · [Language coverage](../CONFORMANCE.md)
