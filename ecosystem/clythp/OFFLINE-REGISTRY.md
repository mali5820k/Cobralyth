# Official Clyth package mirror for V1.0.0, SDK packaging revision 5

`qualified-packages.json` identifies each package, exact version, compiler requirement, release status, dependencies, source and notice SHA-256, and lock checksum. `clyth-repo-store.json` is the native version-1 discovery index used by clythp. The SDK runs independently of this optional download. The mirror contains H2O (h2wire), the HTTP framework (web), crypto and TLS modules, GUI, graphics and native raycore, experimental serial, and sources for debugger components.

## Use without a network

Extract the archive and run the following in the directory containing SHA256SUMS:

```sh
sha256sum --strict -c SHA256SUMS
clythp --registry "$PWD/clyth-repo-store.json" search
clythp --registry "$PWD/clyth-repo-store.json" lock web@0.1.0 -o web.lock
clythp --offline --registry "$PWD" sync web.lock --dest ./installed
clythc build-module ./installed/current/h2wire@0.1.0 --name h2wire -o h2wire.cmod
clythc build-module ./installed/current/web@0.1.0 --name web --module h2wire=h2wire.cmod -o web.cmod
```

The included `locks/web@0.1.0.lock` is an equivalent portable lock for this mirror. The named ZIP and adjacent license companion under releases/NAME/VERSION are ordinary downloadable files. Copy the companion to sources.txt.licenses.json when unpacking a ZIP by hand. Copy it alongside a directly compiled individual source as filename.clyth.licenses.json. A developer can use these sources without clythp; build dependencies in lock order and pass each compiled module with --module. Keep generated notices with outputs.

```sh
unzip releases/digest/0.1.0/digest-0.1.0.zip -d digest-src
cp releases/digest/0.1.0/digest-0.1.0.licenses.json digest-src/sources.txt.licenses.json
clythc build-module digest-src --name digest -o digest.cmod
```

## Supplemental native artifacts

The graphics source package includes the pinned raylib/raygui compilation inputs, notice records and build recipe. supplements/ also contains the packaged musl graphics presenter. The 0.4.0 native TLS research archive carries the expanded RSA, TLS and package-client work, including native explicit certificate policy and directly signed CRL verification, along with sources and qualification records. The mirror also retains the previous 0.3.0 release under its original digest. Its trust-policy, signer deadline and independent-review limitations are documented inside it. Installing the ordinary source packages does not switch an SDK tool's HTTPS transport. The SDK retains its OpenSSL fallback. The independent supplemental archive `clyth-native-service-tools`, provides the independently usable serial helper, HTTP worker supervisor, native HTTPS service and OpenSSL signing helper with their offline reproduction sources. Each supplemental archive contains a qualification boundary and has a SHA-256 entry in `qualified-packages.json`.

## Regenerate and qualify the distribution

From the compiler checkout, with the installed SDK on PATH and all pinned inputs present, run the following. The work directory must be new. The command builds both archives twice, independently republishes the named source releases, compiles their offline installations, tests owner binding locally and verifies the release checksums.

```sh
python3 -B scripts/official-packages/qualify-release.py --cli "$(command -v clythp)" --compiler "$(command -v clythc)" --work "$PWD/.build/official-ecosystem-r5-reproduction" --out "$PWD/dist/artifacts/official-ecosystem/1.0.0-5"
```

## Prepare the GitHub release locally

From the compiler repository, run the following with the installed clythp:

```sh
python3 -B scripts/package-registry.py --cli "$(command -v clythp)" --compiler "$(command -v clythc)" --out .build/official-releases/clyth-official-packages.tar.gz --receipt .build/official-releases/packages.json
python3 -B scripts/stage-official-packages.py --cli "$(command -v clythp)" --archive .build/official-releases/clyth-official-packages.tar.gz --out .build/official-releases/publication
```

The first step requires both sealed native TLS release archives, the qualified revision 4 renderer, and the signed-off native service companion. By default the latter is recovered from the verified revision 4 source mirror. Use `--tls-preview`, `--previous-tls`, `--renderer`, `--previous-mirror` or `--service-tools` for alternate local input paths. The generator verifies all pre-existing source and license identities as well as the retained service companion SHA-256. Each staged package repository reproduces its ZIP and notices with its own build-release.py. The proposed central registry contains references to each independent GitHub release and its curated lock, without hosting its sources. The default generates owner-neutral repository trees and clyth-repo-store.template.json. To prepare actual GitHub URLs, rerun the second command with an explicitly selected --owner and a fresh --out. No command above creates a remote repository or publishes files. The maintainer verifies public download URLs after uploading the reviewed assets.
