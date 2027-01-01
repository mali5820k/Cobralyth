# Publish the official Clyth package registry

The package directory contains the canonical clyth-repo-store.json index and the exact, previously qualified source and notice assets. The registry metadata points to each package’s own GitHub release. The package source, compatibility requirements, dependencies, original licenses and checksums are independently reviewable.

Start with RELEASE-COMMANDS.md and publication-plan.json in the output directory. The commands select the owner and repository already named in that handoff. The SDK's clythp.config.example.json is a configuration example. Review and merge its source entry with any existing user configuration.

1. Check SHA256SUMS before preparing repositories. Each source package can rebuild its ZIP and notice companion under the installed SDK using its own build-release.py.
2. Review the complete release source and independently verify its assets. The prepared source for each tag can live under source/ in the independent repository, preserving existing project README and license files. Source for historical native TLS tags is kept separate.
3. Merge the reviewed source commit before creating the corresponding release. Use that exact commit as the target. If a tag or release exists, compare hashes with published assets first. Preserve the immutable version, notice companion and dependency locks.
4. Once all downloads are available, merge the registry metadata through a reviewed pull request. The central repository overlay preserves the existing README and LICENSE. The maintainer may add links to the registry guide separately.
5. From a fresh, isolated user configuration, search the published index, resolve an exact release, fetch and compile it. A portable lock and an object mirror support offline installations. Keep application and module notices with the resulting outputs.

All generated trees are local. The maintainer controls creation of public repositories, pull requests, tags and release attachments. Keep any GitHub credentials in the user's configured credential provider.

SPDX-FileCopyrightText: 2026 Muhammad H. Ali  
SPDX-License-Identifier: MIT
