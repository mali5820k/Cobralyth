# clyth-protobuf

Read and write Protocol Buffers fields in native Clyth. The runtime is a wire codec for applications that know their field numbers and types. It runs without a schema compiler, generated source or a linked Protobuf runtime. Tested with Clyth v1.1.0 on Linux x86-64.

## Generate Clyth types from a schema

The build-time plugin uses protoc and its Python plugin API. The generated program requires only the Clyth codec. The test uses grpcio-tools 1.86.1 and protobuf 7.37.1. From this checkout run the following commands.

```sh
mkdir -p .build
chmod +x tools/protoc-gen-clyth
python3 -m grpc_tools.protoc -Iexamples/schema --plugin=protoc-gen-clyth="$PWD/tools/protoc-gen-clyth" --clyth_out=.build examples/schema/events.proto
cat .build/events.clyth examples/schema/main.clyth > .build/main.clyth
clythc build-module . --name clyth-protobuf --no-packages -o .build/wire.cmod
clythc build .build/main.clyth --no-packages --module clyth-protobuf=.build/wire.cmod -o .build/schema
.build/schema
bash tests/schema.sh
```

The program prints `/workshop.Events/Echo` and writes event.bin. The generator maps Event to `PbEvent`, label to `p_label`, and emits `encode()`, `decodePbEvent(bytes)` and method paths for unary and streaming RPCs. The checked varint and packed-field paths adapt [Google Protobuf v21.12](UPSTREAM_PROVENANCE.md). Preserve the BSD license in binary and source distributions. Use one standalone proto3 file per generation unit. Supported fields include all integer encodings, bool, bytes and string, both singular and repeated. Repeated numeric fields read both packed and unpacked representations. Unknown wire fields are skipped and not preserved on re-encoding. No message-valued fields, nested definitions, enums, imports, maps, floats, doubles, explicit presence, oneofs or generated transport stubs. Unsupported descriptors fail generation. The path helper supplies the RPC name only. Use grpcUnaryPlain, grpcStreamPlain or GrpcStream from clyth-grpc to send encoded messages.

The generator calculates the bytes of each field tag from the schema. It writes into one local vector and handles a small packed integer run in one pass when even the largest possible values fit a one-byte length. Longer runs use a checked length pass. The public ProtoWriter API remains available for dynamic messages.

When the first singular bytes field in field-number order holds at least 128 bytes, generated code keeps the payload out of the writer buffer. It finishes the surrounding fields separately so Kite can copy the three stable inputs directly into the result in either assignment mode. Regenerate existing encoders to use this form.

## Send an event

The first field is an unsigned event number. The second is its UTF-8 label. Both modes use the same code.

```clyth
import clyth-protobuf

int32 main() {
    ProtoWriter event=new ProtoWriter();
    event.putUInt(1,150);
    event.putText(2,"ready");
    ProtoReader reader=new ProtoReader(event.finish());
    while (reader.next()) {
        if (reader.field()==1) { emitUnsigned(reader.readUInt()); emitByte(32); }
        if (reader.field()==2) { emitText(reader.readText()); }
    }
    emitByte(10);
    return 0;
}
```

Run [the example](examples/event.clyth) from this repository or the extracted manual archive.

```sh
mkdir -p .build
clythc build-module . --name clyth-protobuf --no-packages -o .build/wire.cmod
clythc build examples/event.clyth --no-packages --module clyth-protobuf=.build/wire.cmod -o .build/event
.build/event
```

Expected output is `150 ready`. The encoded message is ten bytes. The first three are `08 96 01` for field 1 and the number 150. Field 2 starts with `12 05` followed by the five bytes of `ready`.

## Run the event example

From this directory with the SDK on your PATH, compile the example using the bundled codec.

```sh
mkdir -p .build
clyth build examples/event.clyth -o .build/event
.build/event
```

## Field operations

Call a writer method with the field number first and the value second. Each successful `next()` consumes one complete field. Check `field()` and use the reader for your schema. Call `next()` again to skip an unneeded field. At end of input it returns false and `field()` returns zero.

| Value | Write | Read | Wire type |
|---|---|---|---|
| Unsigned varint | `putUInt` | `readUInt` | 0 |
| Signed two’s complement | `putInt` | `readInt` | 0 |
| Signed ZigZag | `putSInt` | `readSInt` | 0 |
| Little-endian 32 bits | `putFixed32` | `readFixed32` | 5 |
| Little-endian 64 bits | `putFixed64` | `readFixed64` | 1 |
| Arbitrary bytes | `putBytes` | `readBytes` | 2 |
| Checked UTF-8 | `putText` | `readText` | 2 |

`wire()` reports the numeric wire type. It cannot tell you whether a varint uses ZigZag or whether a byte sequence is text. For example, encoding -65 with `putSInt` produces the unsigned value 129. Reading it with `readUInt` would show 129.

`finish()` returns an independent binary string. Calling `clear()` on the writer leaves that string unchanged. Each reader owns a copy of its input. A bytes field can contain zero bytes. For a nested message pass its encoded bytes to `putBytes` and construct a second reader from `readBytes()`. Repeated unpacked values arrive in stream order.

## Errors and limits

Discard a reader if `next()` throws. Truncated fields, numeric overflow, invalid tags and unsupported wire types have distinct ProtoError cases. Asking for the wrong wire type raises `ProtoError.Type`. Invalid text raises `ProtoError.Text`. A wire error does not establish whether the entire schema is valid.

Only wire types 0, 1, 2 and 5 are supported. There is no group support, automatic schema validation, field merging, runtime descriptor lookup or streaming I/O. The standalone reader uses signed 32-bit offsets and owns a snapshot. Generated decoders keep offsets into a single function argument and copy only the fields they return. Bound your input before construction. Use a separate framing layer for multiple messages.

## Verify and reproduce v1.1.0

Run these commands from the repository root. The comparison requires Python 3.9 or newer with Google's Python protobuf module available. The reference run used 7.37.1. The package itself has no external dependencies.

```sh
bash tests/run.sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/local
(cd .build/local && sha256sum --strict -c SHA256SUMS)
```

Use a new output directory for each build. The tests compile the library separately, exercise both caller modes, compare known bytes, check malformed input and run the allocator audit. The independent comparison checks 142 messages per mode.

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
