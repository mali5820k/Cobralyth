# clyth-logging

Use `stdout` for output and `stderr` for diagnostics. Both provide `print`, `println` and `printf`. A format string accepts `%s` for each string argument and `%%` for a percent sign. Invalid patterns and argument counts raise LogError.Format before anything is printed. There are no C varargs. On Linux the diagnostic stream reopens /dev/stderr for append, so a descriptor that cannot be reopened is unsupported.

```clyth
import clyth-logging
int32 main() {
    stdout.println("Hello, world!");
    Vector<string> files=["settings.json"];
    stderr.printf("Could not load %s\n",files);
    return 0;
}
```

The [example](examples/console.clyth) prints Hello, world! on standard output and Could not load settings.json on standard error.

## Rotate log files

Reserve a dedicated basename in a private directory for one writer. The first write in each run **replaces slot .0**. Each rotation replaces the next numbered file, then wraps around. Do not use an existing log basename if its contents need to survive restarts.

```json
{"level":"info","maxBytes":1048576,"files":3}
```

```clyth
FileLogger log=new FileLogger("service.log",readTextFile("examples/log.json"));
log.info("Listening on localhost");
log.close();
```

The [file example](examples/log.clyth) creates service.log.0. Choose debug, info, warn or error. The threshold is inclusive. The byte limit includes the prefix and newline. Choose 1 to 10 files and 1 to 999999999 bytes per file. Oversize or multiline entries raise an error. Filtered entries do no file I/O. Each accepted entry is written synchronously and closed before return. A write failure closes the logger. This version prioritizes clear error handling over throughput. It does not coordinate concurrent writers.

## Build and test

Run these commands from this module directory with the complete v1.1.0 SDK on your PATH. All module imports resolve offline. The tests use local files or loopback sockets.

```sh
mkdir -p .build
clythc build examples/console.clyth -o .build/console
.build/console
clythc build tests/check.clyth -o .build/check
python3 -B tests/check.py .build/check
```

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/release
(cd .build/release && sha256sum --strict -c SHA256SUMS)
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
