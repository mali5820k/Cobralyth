
# MECC OG Reference Model

This is a small executable reference model for the intended MECC OG semantics.

It is deliberately not a compiler implementation. Its job is to act as a semantic oracle
for the Clyth ownership/lowering implementation.

## Invariants modeled

- exactly one owner per Entity
- aggregate/value copies create borrows/views, not owners
- backing identity includes Entity + slot + generation
- repeated slot replacement creates G, G+1 rather than retargeting old borrows
- return/member/index projections preserve backing identity
- ownership may promote to the nearest common sufficient lifetime
- cleanup occurs after the final known borrower endpoint
- solved relationships require no ownership runtime state

## Run

```bash
python3 tests.py
```

The original model above is the recovered baseline. From the project root,
run the replacement contract and its structural-work benchmarks with:

```sh
python3 -B -m unittest discover -s mecc_og_reference_model -p 'test*.py' -v
python3 -B mecc_og_reference_model/bench.py
```

The end-to-end cases exercise explicit non-tree outlives constraints,
competing copy candidates with exclusive cleanup slots, and borrowed-field
forwarding through a recursive call graph. They run through Python plan
production. The compiler's production integration is a separate gate.

## Current test shapes

1. aggregate copy preserves one backing Entity
2. returned aggregate field preserves backing lineage
3. generation G remains distinct from G+1
4. nested/index projection preserves backing identity
5. exactly one owner remains after copies

## Intended next extensions

- ambiguous generation rejection
- cross-function summaries
- exception-edge cleanup
- nested container ownership
- common-ancestor thread region
- publication/reentrancy negatives
- lowering-plan comparison against Clyth OG output
