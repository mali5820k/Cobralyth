# General Core return-storage forwarding

This pass has no yyjson, container, string-helper, or function-name whitelist.
The normal Clyth value ABI already returns owned backing storage and forwards
fresh call results. The missing case was a named local: return lowering cloned
its storage, then destroyed the original. The Core ownership projection now
proves when that clone can be replaced by transfer of the original allocation.
No public ABI, language semantics, or production flags change.

The projection is used for complete semantic bodies that the current scalar
CoreFunction graph cannot represent. It is a Core-owned typed storage/effect
certificate; it is not a claim that all fallback AST lowering is now full Core.
Materialization, writes, audited calls, and selected return transfers retain
source identities. A verifier checks the certificate and a small cost rule
permits a transfer only when it removes a copy without runtime tests. LLVM still
owns inlining, scalar replacement, dead stores, instruction selection, and the
machine cost model.

Legality requires a private top-level owned local of exactly the result type,
a closed value tree, no user constructor/destructor/parent view/callable/pointer field, and
an exhaustive use walk. Provenance distinguishes an owned value, the owning
slot's address, a single field/element borrow, and intrinsic string-byte borrows. Aliases monotonically accumulate
across both branches and loop backedges. Distinct declarations with the same
name, recursive/unknown effects, unsupported expressions, exhausted proof
budgets, identity conversion, pointer arithmetic, and borrow escape reject.
Internal borrowed callees are audited in their defining namespace. Foreign,
indirect, variadic, callback, and unmodeled method/generic effects involving the
candidate reject. Ordinary value copies establish independent storage; they
are not silently treated as borrow aliases. A field merely named `length` is
not an intrinsic length operation.

At an accepted return, lowering verifies the local witness, loads its value,
nulls only that owning slot, and follows the existing return protection and
cleanup order. Other locals retain their cleanup order. Before the transfer,
ordinary exceptional cleanup remains active. Functions containing unmodeled
catch/lambda control flow conservatively retain copying. FFI return conversion
and callback ABI lowering are unchanged.

Validity is emission-local: built after semantic/estate/RTTI freeze, consumed
by the same function, reset for every function, never reused across a mutation.
The projection is separate from scalar Core pass mutation. There is no global
mutable proof mark or producer-order budget.

Coverage: named strings, arrays, plain aggregate value trees, nested managed
fields, conditional returns of the same local, and fresh result wrapper chains.
Limits: multiple candidate locals, observable constructors/destructors, self-referential
layouts, borrowed parameters, unknown effects, and unsupported control flow
retain the existing path. This is storage forwarding under Clyth's existing
owned-pointer ABI, not a new universal `sret` calling convention.

Oracle: `rvo/scripts/focused.py` checks positive and negative generated proof
facts and runtime behavior. `check_heap.py` compares enabled/disabled paths with
actual allocation interception. `measure_returns.py` freezes and hashes binaries,
uses matched inputs and flags, pins execution, interleaves all lanes, and retains
individual samples. No library-specific optimization was introduced.

A second Core rule consumes a fresh full-expression temporary after a scalar
field/index/length read, or forwards an owned field/element before retiring the
parent. It requires a closed constructor/destructor-free value tree, a known
expression origin, and no parent-view/RTTI ambiguity. Owned-slot forwarding
clears only the extracted slot; existing cleanup handles the remaining tree.
Unknown casts, borrowed parents, pointer fields, user cleanup, and parent views
retain their previous path. This fixes a baseline leak reproduced with the rule
switched off (2 allocations / 57 bytes); the enabled control finishes at zero.
It does not claim to repair every pre-existing temporary lifetime case outside
this proven closed-value subset.
