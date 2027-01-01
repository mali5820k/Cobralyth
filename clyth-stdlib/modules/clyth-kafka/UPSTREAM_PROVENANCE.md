# Implementation provenance

Original Clyth contributions are copyright (c) 2026 Muhammad H. Ali under MIT. Upstream terms remain in effect for the adapted portions.

## [apache/kafka 3.9.0](https://github.com/apache/kafka/tree/84caaa6e9da06435411510a81fa321d4f99c351f)

Copyright 2024 The Apache Software Foundation.

Revision `84caaa6e9da06435411510a81fa321d4f99c351f` under [Apache-2.0](licenses/kafka/LICENSE). The [adapted source](https://github.com/apache/kafka/blob/84caaa6e9da06435411510a81fa321d4f99c351f/clients/src/main/java/org/apache/kafka/common/record/DefaultRecordBatch.java) has SHA-256 `501bc0d4a21aa60e3daeca4b72351396bc85c1b738ea430ac6c4109af994e768`.

The batch writer adapts DefaultRecordBatch.writeHeader. Clyth implements Produce v3, Fetch v4, Metadata v4 and ListOffsets v2, including ordered headers, nullable fields and partition routing. The pinned franz-go broker and kmsg descriptions serve as test and wire-layout references only. Clyth provides the cursor, CRC-32C loop, length checks, single-partition API and socket lifecycle.

## Dependencies and references

The independent test broker is [franz-go kfake](https://github.com/twmb/franz-go/tree/4c0e0b0782a0/pkg/kfake), BSD-3-Clause. The Go test harness and its module lock live in tests/broker. Neither the broker nor Go is a runtime dependency. The Apache NOTICE is preserved verbatim. Its references to other Apache distribution components do not imply they ship in this port.

The Kafka SASL handshake and authentication framing, seed routing and live fixture are Clyth additions. The SCRAM exchange uses the pgx adaptation in clyth-tls. Apache Kafka 4.1.2 and a JVM run only in the live integration test. No broker binaries are redistributed.
