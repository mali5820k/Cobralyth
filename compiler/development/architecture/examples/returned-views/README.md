# One vector, three return choices

Build the helper once, then run both clients from this directory with Clyth v1.1.0.

```sh
mkdir -p build
clythc build-module vectors.clyth --name vectors -o build/vectors.cmod
for mode in share copy; do
    clythc build "$mode.clyth" --module vectors=build/vectors.cmod -o "build/$mode"
    "./build/$mode"
done
```

[The helper](vectors.clyth) uses share-by-default. Its ordinary parameter borrows the input. Returning that input keeps the borrow, while returning a snapshot or a new vector gives the caller a separate owner. The helper fills the caller’s empty vector with 2 and 3 and scales it to 20 and 30. The [sharing client](share.clyth) assigns the returned view directly. The [copying client](copy.clyth) spells the same borrow with `view<Vector<int32>>`. Both print the following output.

```text
original 99 30
snapshot 20 7
computed 40 8
```

Writing 99 through the returned view changes the original. The snapshot starts as a deep copy and the computed vector starts at 40 and 60. Their later writes stay separate. To test the lifetime of the returned alias, insert `original = null;` before the write to `shared[0]` and end the function immediately after the write with `return shared[0] - 99;`. In share mode, the alias keeps the vector alive. In copy mode, the explicit borrow expires and Kite rejects the write. Both modes reject a later read through the cleared name.
