# Verify the standard library in Clyth 1.1.0

Work in this directory of the Cobralyth checkout. Edit the prelude under `core/src/` or a module under `modules/`. Keep each module's sources, tests, licenses and notices together. Add new distribution files to the sorted `release-files.txt` inventory. Keep generated objects and local registries outside the source tree.

Run these commands from the Cobralyth root.

```sh
./build.sh
python3 -B clyth-stdlib/tools/notices.py --check
python3 -B clyth-stdlib/tools/release.py --sdk dist/clyth-1.1.0
python3 -B compiler/development/architecture/check-release-examples.py "$PWD/dist/clyth-1.1.0/bin/clyth"
```

The builder computes the catalog and dependency locks in a private directory. For an intentional change, review the installed `share/clyth/stdlib/modules.json`, core `package.json` and the core and module `release.lock` files against the checkout. Bring the corresponding source records up to date before running the release verification. The verifier rebuilds package objects locally and compares the target prelude, notices, runtime and every module against the selected SDK.

The [SDK packaging script](../compiler/development/architecture/build-distributions.py) uses that installation for the portable archive, RPM and DEB. Its source archive includes this directory. Publish one compiler release with the matching standard library. Users can run the supplied modules offline without configuring a package registry.
