# Implementation provenance

Original Clyth contributions are copyright (c) 2026 Muhammad H. Ali under MIT. Upstream terms remain in effect for the adapted portions.

## [protocolbuffers/protobuf v21.12](https://github.com/protocolbuffers/protobuf/tree/f0dc78d7e6e331b8c6bb2d5283e06aa26883ca7c)

Copyright 2008 Google Inc.  All rights reserved.

Revision `f0dc78d7e6e331b8c6bb2d5283e06aa26883ca7c` under [BSD-3-Clause](licenses/protobuf/LICENSE). The [adapted source](https://github.com/protocolbuffers/protobuf/blob/f0dc78d7e6e331b8c6bb2d5283e06aa26883ca7c/src/google/protobuf/parse_context.h) has SHA-256 `d28053688a427604f7e876f37aa9bf96e5efabe3daf984010b30c6dbafcb104e`.

The Clyth cursor ports VarintParse and the bounded packed-run loop in ReadPackedVarintArray from parse_context.h. It checks every byte against the current field limit and rejects overflow. The generator adapts EpsCopyOutputStream::WriteVarintPacked in io/coded_stream.h to compute the packed length and write directly into the outer writer. No raw pointers or spare bytes beyond the input are assumed. Clyth emits a stable three-part string expression for large payloads followed by other fields. Clyth generates constant tags and field writes into one local vector. It fills in a single length byte only when the maximum possible packed size fits. It also generates streaming RPC path helpers.

## Dependencies and references

The rest of the wire implementation follows the [encoding guide](https://protobuf.dev/programming-guides/encoding/). The generator uses the public protoc plugin API. Google Protocol Buffers (BSD-3-Clause) and grpcio-tools (Apache-2.0) are external development tools, absent from the runtime. The upstream C++ runtime is used only for comparison. The adapted routines are native Clyth. The [packed writer source](https://github.com/protocolbuffers/protobuf/blob/f0dc78d7e6e331b8c6bb2d5283e06aa26883ca7c/src/google/protobuf/io/coded_stream.h) has SHA-256 `6f7b21887ca55ee7eefa5add27ed1026567bbf8e7cabe74b9334d7650a527ab6`.
