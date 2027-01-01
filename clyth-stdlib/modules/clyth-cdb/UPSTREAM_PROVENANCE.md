# Implementation provenance

Original Clyth integration is MIT licensed. Each component below retains its original source headers and license records. Internal imports were combined into a single module. BLAKE2b-256 identifies each input archive.

- [cdb@0.1.0](provenance/cdb/UPSTREAM_PROVENANCE.md) · [cdb notices](provenance/cdb/ExternalLicenses.json) · `f3c4c140052031067a619f2e4aefb0823e9030980b641c595d83782d39a4fafd`
- [cdb_fingerprint@0.1.0](provenance/cdb_fingerprint/UPSTREAM_PROVENANCE.md) · [cdb_fingerprint notices](provenance/cdb_fingerprint/ExternalLicenses.json) · `b5a1c996180e8addf319a1fce16c72fa36e0fe6b542f753231e299cdbc57482f`
- [cdb_cli@0.1.0](provenance/cdb_cli/UPSTREAM_PROVENANCE.md) · [cdb_cli notices](provenance/cdb_cli/ExternalLicenses.json) · `14b4d6898ee323efed5b2d799ed0154424d8c5b9949e63c37cbbf9959d61d01a`
- [cdb_gui@0.2.1](provenance/cdb_gui/UPSTREAM_PROVENANCE.md) · [cdb_gui notices](provenance/cdb_gui/ExternalLicenses.json) · `4b54f0a7c5133b4b6792a99de4a183d6c02320ee53f27a96292fc134374ac033`

The standalone console, expression reader and source map reader are original Clyth work. The MIT-licensed Linux adapter in tools/cdb_cli/linux.c reads the ELF section, starts the selected program, mediates a local socket pair and creates private recordings. The SDK links this adapter with the Clyth command controller, musl and mimalloc. The command parser and evaluator have no GDB, Python or JIT dependency. Python is used during builds and for the test harness.
