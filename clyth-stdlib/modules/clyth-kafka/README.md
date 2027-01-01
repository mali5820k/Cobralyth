# clyth-kafka

Find a Kafka partition leader, publish a batch and fetch an exact offset. Tested on Linux x86-64 with Clyth v1.1.0. Both assignment modes can import this package.

## Produce and fetch

Construct `KafkaPartition` with a known leader IPv4 address in host order, port, topic and partition. `produce(value, unixMilliseconds)` sends one binary value and returns the broker offset after a leader acknowledgement. Supply the actual event timestamp for application use. `fetch(offset)` returns the value at that exact offset within the first returned batch. Each operation owns its connection and closes it on return or throw.

For several unkeyed messages with one timestamp, pass a vector of 1 to 4,096 strings to [produceMany](examples/batch.clyth). It returns the first offset. The reader checks the batch checksum, follows the record offsets and skips keys and headers. Missing values and tombstones raise KafkaError.Empty. A zero-length string is a valid message.

```clyth
Vector<string> values=new Vector<string>();
values.push("created");
values.push("paid");
int64 first=log.produceMany(values,1700000000000);
string payment=log.fetch(first+1);
```

The [example](examples/roundtrip.clyth) uses a fixed test timestamp and topic events, partition zero. It prints `Clyth event`. The test starts an independent local broker and writes three records. Go is only required to build the test broker.

## Find the leader and read keyed records

Pass a bootstrap broker to the same constructor and call `refreshLeader()`. It requests metadata without enabling topic creation. Only a fully parsed and resolved address replaces the route. Refresh again after a leadership change. Writes are never replayed automatically.

```clyth
KafkaPartition log=new KafkaPartition(2130706433,9092,"events",0);
int32 leader=log.refreshLeader();
int64 begin=log.earliestOffset();
int64 end=log.endOffset();
if (begin<end) {
    KafkaRecord row=log.fetchRecord(begin);
    if (row.hasKey) { emitText(row.key); }
    if (!row.tombstone) { emitText(row.value); }
}
```

The end offset is exclusive. Retention and compaction can leave gaps. `offsetAt(unixMilliseconds)` queries a timestamp and raises KafkaError.Empty if no offset matches. Each offset query is independent. The addresses in the broker metadata must be reachable over IPv4.

[The three-broker example](examples/discovery.clyth) uses `produceRecords` to send an empty value and a deletion for the same key. Set `hasKey` even for an empty key. Set `tombstone` for a null value. `addHeader(name,value,isNull)` preserves order and duplicate names. Use an empty string for null fields. The caller owns the returned record, including its headers. The simpler `fetch` treats a deletion as KafkaError.Empty.

Requires Metadata v4 for discovery, ListOffsets v2 for offset queries, Produce v3 and Fetch v4. The test suite uses a protocol simulator and a separate three-node Apache Kafka fixture. Automatic retry of writes, transport encryption, compression, transactions, consumer groups and offset commits remain unsupported. Use only on a trusted network with compatible API versions. The client limits aggregate data to 900,000 bytes (including keys, header fields and two bytes per header) and the response to 2 MiB. A timeout during production leaves delivery uncertain. Do not retry blindly.

## Build and test

Run these commands from this module directory with the complete v1.1.0 SDK on your PATH. All module imports resolve offline. The tests use local files or loopback sockets.

```sh
mkdir -p .build
clythc build examples/roundtrip.clyth -o .build/example
(cd tests/broker && go build -o ../../.build/broker .)
python3 -B tests/interop.py .build/broker .build/example
clythc build examples/batch.clyth -o .build/batch
python3 -B tests/interop.py .build/broker .build/batch --batch
clythc build examples/discovery.clyth -o .build/discovery
python3 -B tests/interop.py .build/broker .build/discovery --cluster
clyth-memcheck tests/check.clyth
```

## SCRAM and leader loss

Call `log.useScramFile("client","password")` before discovery. Supply a private file containing 1 to 1,024 prepared password bytes with no trailing newline. Use `log.addSeed(address,port)` for alternate bootstrap addresses and `log.requireAllReplicas()` for acknowledgement by all in-sync replicas. On leader loss call `log.refreshLeader()`. The caller must resolve any uncertain delivery before resubmitting a write.

This profile uses SCRAM-SHA-256 over SASL_PLAINTEXT. Messages are visible on the network. Use only on an isolated, trusted network. To run the [live test](tests/live.py), point KAFKA_HOME at an unpacked Apache Kafka 4.1.2 distribution with Java available. After the offline setup above, run

```sh
clythc build tests/live.clyth -o .build/live
python3 -B tests/live.py "$KAFKA_HOME" .build/live
```

The test creates a disposable loopback KRaft cluster, rejects a bad password, writes a replicated record, stops its leader and checks both offsets after election. It does not contact a configured production broker.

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
