# Native Clyth JSON

`JsonDocument.parse(string)` validates a complete counted UTF-8 document. It returns false on malformed input and resets the document on each parse. `write()` returns independent compact JSON, preserving object member order, duplicate keys and the exact spelling of numbers. Invalid documents serialize to the empty string. The reader and writer handle embedded NUL through JSON escapes. Allocation failures follow the compiler's ordinary cleanup path.

The V1 implementation in `json.clyth` keeps decoded bytes and token offsets in Clyth vectors. It implements the JSON grammar independently. The separate C yyjson executable supplies expected behavior in differential tests. The older yyjson-derived Clyth reader has its own [translation provenance](../../../module-src/runtime/yyjson_clyth/PROVENANCE.md). The [optional native binding](../../../optional/yyjson) calls yyjson through the C ABI. The reader preserves number tokens verbatim. For incremental input, call `begin()`, pass successive counted strings to `feed(chunk)`, then call `finish()` to validate the complete document. The development SDK bundles the reader and its owning model as an implicit standard module. `JSON.parse(text)` returns a model, `root()` returns an independent value, and `setRoot(value)` commits a replacement. String-key indexing, `keys()`, `at(index)`, `put` and `replaceElement` operate on counted values. `entries()` yields an owning vector of key/value snapshots in input order and preserves duplicate keys. `values()` returns independent snapshots of array elements. Editing either result leaves the model untouched until an explicit replacement. The source module used by older SDKs resolves to the same parser file.

From the repository root, these commands run the application with the public compiler. Each parse iteration owns a fresh document. Write iterations reuse a parsed document.

```sh
out=.build/json-app
mkdir -p "$out/tmp"
export TMPDIR="$PWD/$out/tmp"
./dist/clythc build-module packages/native/json/json.clyth --name json -o "$out/json.cmod"
./dist/clythc build benchmarks/clyth/json/native.clyth --module "json=$out/json.cmod" -o "$out/json"
printf '%s\n' '{"name":"a\u0000b","values":[1.00,-0,true]}' > "$out/input.json"
"$out/json" check 1 "$out/input.json"
"$out/json" parse 100 "$out/input.json"
"$out/json" write 100 "$out/input.json"
cc -O2 -Iecosystem/upstream/yyjson/src ecosystem/tests/yyjson_oracle.c ecosystem/upstream/yyjson/src/yyjson.c -o "$out/oracle"
python3 -B ecosystem/tests/json_differential.py --native "$out/json" --native-arg check --native-arg 1 --oracle "$out/oracle" --out "$out/differential.json"
```

With the development SDK build the same application directly with `"$cli" build benchmarks/clyth/json/native.clyth -o "$out/json"`. Its built-in JSON module requires no external binding.
