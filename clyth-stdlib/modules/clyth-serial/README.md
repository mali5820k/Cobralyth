# clyth-serial

Linux serial communication, terminal restoration and bidirectional child supervision. Physical loopback requires a wired adapter.



## Install and test

Run from this module directory with the Linux x86-64 v1.1.0 SDK on your PATH. The compiler resolves imports offline.

```sh
clythc build tests/check.clyth -o check
./check
```

Use `import clyth-serial` in application source. Direct dependencies: none. The source archive is named `clyth-serial.tar.gz`. For manual builds use the same module names with `build-module --name` and `--module`. The standard library is a compiler target.

## Physical loopback

Use a spare adapter with TX wired to RX at matching voltage levels. Disconnect external equipment. Do not select a console or another program’s port. Replace the example path with the adapter's actual path. This sends four bytes at 115200 baud, 8N1, then checks the reply and restoration of the terminal settings.

```sh
clyth build examples/serial/exchange.clyth -o exchange
python3 -B tests/loopback.py --app ./exchange --device /dev/ttyUSB0 --confirm-loopback
```

See [child supervision](tests/duplex/README.md) for an isolated test without hardware. The Linux ARM64 guest tests use simulated terminals. No physical board or serial link is claimed.

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/local
(cd .build/local && sha256sum --strict -c SHA256SUMS)
```

## Licensing & Implementation Provenance

| File | Description |
|---|---|
| [LICENSE](LICENSE) | MIT license covering original Clyth contributions, adaptations, and modifications. |
| [UPSTREAM_PROVENANCE.md](UPSTREAM_PROVENANCE.md) | Technical provenance, pinned upstream commits, original authors, applicable licenses, adapted components, and Clyth-specific modifications. |
| [ExternalLicenses.json](ExternalLicenses.json) | Canonical machine-readable external licensing records, including applicable license texts and copyright notices. |
| [ExternalLicenses.md](ExternalLicenses.md) | Generated human-readable representation of the external licensing records. |

Applicable upstream license terms and copyright notices remain in effect for their respective components. Retain original notices and the generated `.licenses.json` when redistributing compiled modules or applications. Run `python3 scripts/render-licenses.py --check` to verify the local inventory.


### Upstream Acknowledgment & Maintenance Responsibility

Clyth gratefully acknowledges the original developers, maintainers, and contributors whose open-source implementations have contributed to the development of its compiler, standard library, and package ecosystem.

Where an upstream implementation has been ported, translated, or adapted into Clyth, the resulting implementation is independently developed and maintained by the Clyth project. These adaptations are not official upstream releases and do not imply endorsement, affiliation, or maintenance responsibility on the part of the original developers.

Bug reports, feature requests, performance concerns, and support requests specific to Clyth implementations should be directed to the respective Clyth repository rather than to the original upstream maintainers.

All applicable upstream copyrights, licensing terms, and implementation provenance are preserved and acknowledged.
