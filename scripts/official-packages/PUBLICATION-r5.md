# Release the official Clyth packages

This is a local publication handoff. By default the GitHub owner is unset. The central clyth-repo-store repository contains a small version-1 discovery index template, dependency locks, release metadata and the qualified V1.0.0 package manifest. Each sibling repository holds its own maintainable source, original license material and independent build-release.py entrypoint. release-assets/ contains the exact source and attribution downloads for the proposed GitHub release tags.

1. Verify SHA256SUMS. When the owner has been selected, regenerate in a fresh output directory with explicit --owner. Review the resulting clyth-repo-store.json and all proposed GitHub URLs. The owner-neutral default generates no public download targets.
2. Create each package repository under that owner, review its sources and commit the tree. Reproduce its source ZIP and notice companion with the installed clythp; both digests must match the prepared assets.
3. Publish the corresponding version tag and exact assets. Check the actual public HTTPS downloads and redirect behavior before merging its reviewed registry metadata. Grant contributors package-level ownership independently of compiler releases.
4. Publish the reviewed registry index and qualified-packages.json. Users can copy the example registry source into their existing ~/.clythp.json. Prefer a reviewed registry commit in the raw URL where a stable snapshot is required.

Supplemental releases with the same repository name share an independent source tree for the latest version and retain each version’s immutable assets under its original tag. For the TLS preview, the previous 0.3.0 archive and the 0.4.0 archive are separately identified in the versioned manifest.

The staging program does not create remote repositories, request credentials, upload release assets or edit user configuration. It exercises live clythp dependency resolution against the prepared index file and installs the resulting HTTPS locks from an offline object mirror. Public availability is verified by the maintainer after publication.
