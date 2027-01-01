# clyth-sql

Use PostgreSQL for live queries and updates. Open a closed SQLite file when you need to inspect its stored rows. Both clients use native Clyth. The package uses clyth-tls for SCRAM authentication. There is no libpq, Go or SQLite dependency in the application.

## Parameterized PostgreSQL query

The [query example](examples/query.clyth) connects to 127.0.0.1 on port 5432 as tester. It reads a private file called password with exactly 32 prepared bytes, without a line ending. The query prints `43`. Use the test below to create a disposable server instead of configuring an account.

```clyth
PgParams values=new PgParams();
values.add("42");
SqlRows result=db.query("select $1::integer + 1",values);
db.close();
emitText(result.value(0,0)+"\n");
```

Pass the address in host order and a timeout in milliseconds. The connection owns the socket. Results own their data after close. Pass parameters separately from SQL. `addNull()` sends SQL NULL. Check `isNull(row,column)` before `value`. Call `begin()` and `commit()` for a transaction. Roll back after a database error. Discard the connection after a transport, timeout or protocol failure.

This port implements selected pgx startup, query and authentication paths. It supports one statement per extended query, text parameters and text results up to 16 MiB. It has no connection pool, replication, binary codecs, channel binding or encrypted PostgreSQL transport. Use SCRAM-SHA-256 only on a trusted isolated network. Use prepared passwords. No SASLprep conversion is performed.

## Read a SQLite snapshot

The [snapshot example](examples/snapshot.clyth) prints each book title. Create its input once with `sqlite3 books.db "CREATE TABLE books(title TEXT); INSERT INTO books VALUES('Orbit');"`. Close SQLite before reading. The output is `Orbit`.

`SQLiteSnapshot.table(name)` returns physical rowid records. Indexes are zero-based. Use `width`, `integer`, `text`, `blob` and `isNull` for stored columns. A rowid alias can have a NULL stored value. Read its actual identifier from `rowIds`. This reader does not run SQL or write to SQLite. It accepts a completed UTF-8 rollback-journal database up to 64 MiB, 100,000 rows and 500,000 fields. WAL, REAL values and WITHOUT ROWID tables are outside this profile. Do not read a database being modified or one awaiting journal recovery.

Set PG_BIN to the directory containing PostgreSQL initdb and postgres. Run the following as a normal user with Python 3 and its sqlite3 module.

## Build and test

Run these commands from this module directory with the complete v1.1.0 SDK on your PATH. All module imports resolve offline. The tests use local files or loopback sockets.

```sh
mkdir -p .build
clythc build tests/postgres.clyth -o .build/postgres
python3 -B tests/postgres.py "$PG_BIN" .build/postgres
clythc build tests/sqlite.clyth -o .build/sqlite
python3 -B tests/sqlite.py .build/sqlite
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
