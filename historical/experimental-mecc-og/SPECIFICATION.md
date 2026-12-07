# MECC OG
## Managed Entanglement for Collapsable Collections

MECC OG is Clyth's modernized single-owner memory-management architecture, inspired directly by the original Entanglement Component design.

Its goal is simple:

> Write C-like code. Let Kite IR determine ownership, borrowing, lifetime placement, transfer, promotion, and cleanup. Emit ordinary native code when the ownership graph can be solved.

MECC OG does **not** use reference-counted ownership.

There is always exactly one owner for every Entity.

All other accesses are borrows.

---

# 1. Core Rules

1. Every Entity has exactly one owner.
2. Ownership is never implicitly shared.
3. Every non-owner reference is a borrow/view.
4. Containers and Estates are preferred ownership roots.
5. Ownership may move to a longer-lived owner when required.
6. Core chooses the smallest lifetime that safely dominates every borrower.
7. Explicit copying creates a new independent Entity.
8. Borrow cycles do not imply ownership cycles.
9. Reference counting is not part of MECC OG.
10. Proven EC relationships disappear before native lowering.

---

# 2. EC Entities

An EC Entity is any allocation, object, value, container-owned element, or Estate-owned object participating in MECC OG.

An Entity:

- has one owner;
- may have multiple borrowers;
- may move between owners;
- may be promoted to a longer-lived owner;
- may be copied into a new independently owned Entity;
- is destroyed deterministically when its owner lifetime ends.

---

# 3. EC Sockets

EC Sockets are **Kite IR ownership/access abstractions**.

They are not C++ smart pointers.
They are not runtime reference-counted objects.
They are not intended to survive lowering when Core has solved the relationship.

Conceptually, Core may use:

```text
OwnerSocket<Entity>
BorrowSocket<Entity, Owner>
```

An `OwnerSocket` means:

```text
this ownership root is responsible for Entity cleanup
```

A `BorrowSocket` means:

```text
this access remains valid only while Owner remains alive
```

When proven statically:

```text
OwnerSocket -> erased
BorrowSocket -> erased
```

LLVM receives ordinary native pointers, values, moves, and cleanup.

---

# 4. Ownership Selection

Ownership is solved from the complete lifetime graph rather than statement order.

Rules:

1. The owner must outlive every borrower.
2. Prefer the shortest lifetime that safely dominates every borrower.
3. At the same lifetime/scope, a structured container or Estate outranks a scalar variable.
4. Preserve an existing owner when multiple candidates are otherwise equivalent.
5. If a longer-lived borrower appears, promote ownership only as far as necessary.
6. Explicit move overrides inferred placement.
7. Explicit copy creates a new Entity and independent owner.

Example:

```clyth
int* x = null;
int*[10] xList = [0];

int testFunc() {
    int* myInt = new 10;
    int*[2] localXList = [0];

    localXList.push(myInt);
    x = myInt;
    xList.push(myInt);

    return *myInt;
}
```

Final inferred ownership:

```text
xList       = owner
x           = borrow/view
localXList  = borrow/view
myInt       = borrow/view
```

The result does not depend on whether `x = myInt` happens before or after `xList.push(myInt)`.

---

# 5. Containers Own Their Data

Containers are natural ownership regions.

Examples:

- Vector
- List
- Map
- Set
- arrays
- object aggregates
- user-defined containers

When a value is inserted into a container, that container becomes an ownership candidate.

Other containers may refer to the same Entity without becoming owners.

Example:

```clyth
List<User> users;
Map<int, User*> byId;
Set<User*> active;
```

Core may infer:

```text
users
    owns User objects

byId
    owns index entries
    borrows User objects

active
    owns membership entries
    borrows User objects
```

No copied `User`.
No shared ownership.
No reference count.

---

# 6. Ownership Promotion

If the current owner does not live long enough for every borrower:

```text
ShortContainer
    owns X

LongContainer
    borrows X
```

Core may rewrite the ownership graph as:

```text
LongContainer
    owns X

ShortContainer
    borrows X
```

Ownership therefore gravitates toward the smallest sufficiently long-lived owner.

Promotion is a compile-time ownership transformation, not runtime shared ownership.

---

# 7. Estate Ownership

An Estate is a hierarchical ownership area containing Entities and optionally nested Estates.

Example:

```text
ConnectionEstate
├── Socket
├── Session
└── RequestEstate
    ├── Request
    ├── Buffer
    ├── Headers
    └── Response
```

An Estate owns everything assigned to it.

Borrowing from an Estate means:

```text
borrow_lifetime <= estate_lifetime
```

If this condition is not currently true, Core may:

1. promote the Entity;
2. promote a sub-Estate;
3. split an Estate;
4. extend the Estate lifetime.

The compiler should prefer the smallest ownership area that satisfies all borrower lifetimes.

---

# 8. Estate Splitting

MECC OG must avoid unnecessary lifetime amplification.

Given:

```text
RequestEstate
├── HugeBuffer
├── ParserTree
└── Token
```

if only `Token` needs a longer lifetime:

```text
RequestEstate
├── HugeBuffer
└── ParserTree

ConnectionEstate
└── Token
```

Core should split/promote the minimum ownership subgraph rather than extending the entire Estate.

---

# 9. Transfer Semantics

The original EC transfer ideas remain valid, but Kite IR should normally synthesize them automatically.

## transfer

Move ownership from one owner to another.

```text
Owner A
    owns X

transfer X

Owner B
    owns X
```

A no longer owns X.

## ftransfer

A transfer whose safety is already fully proven by Core.

Lowering should normally be indistinguishable from a native pointer/value move.

## ctransfer

Copy-transfer.

```text
A owns X

ctransfer X -> B

A owns X
B owns X'
```

`X'` is an independent allocation/value.

---

# 10. Borrowing

A borrow never owns.

Multiple borrows may refer to one Entity:

```text
Estate E
    owns X

A borrows X
B borrows X
C borrows X
```

If every borrow lifetime is statically known:

```text
zero runtime ownership state
```

The borrows become ordinary native pointer/reference operations.

---

# 11. Dynamic EC Sockets

When Core cannot fully prove a borrow lifetime statically, MECC OG may preserve a **dynamic EC relationship**.

This still does not create shared ownership.

The owner remains unique.

A dynamic EC socket may temporarily encode:

```text
borrow still active
owner cleanup must wait
```

or:

```text
ownership handoff occurs at runtime
```

This is runtime ownership orchestration, not reference counting.

There is no owner count.

There is no shared-owner control block.

There is no `Rc`/`Arc`/`shared_ptr` equivalent.

---

# 12. Dynamic Estate Lifetime

If a borrow requires an Estate to survive longer and the lifetime cannot be completely resolved at compile time:

```text
Estate E remains the unique owner
```

The runtime may delay Estate reclamation until the unresolved borrow completes.

The runtime tracks the Estate lifetime obligation, not an object ownership count.

Where possible, Core should later erase this dynamic guard through stronger analysis.

---

# 13. No Reference Counting

MECC OG contains no reference-counted ownership fallback.

Do not implement:

- per-object reference counts;
- shared-owner counts;
- atomic owner counters;
- `shared_ptr`-style control blocks;
- RC estate ownership.

If Core cannot resolve a lifetime statically, use:

1. ownership promotion;
2. Estate promotion;
3. Estate splitting;
4. deferred deterministic cleanup;
5. dynamic borrow guards;
6. dynamic ownership handoff.

Ownership always remains singular.

This also removes the possibility of reference-count overflow as a memory-management failure mode.

---

# 14. Nested Containers

Containers may recursively own other containers.

Example:

```text
WorldEstate
└── List<Scene>
    └── Scene
        ├── Vector<Entity>
        │   ├── Player
        │   └── Enemy
        └── Map<Id, Entity*>
            └── borrows Vector entities
```

Nested ownership remains hierarchical.

Secondary indexes/views borrow from the actual owning container.

---

# 15. Container Growth and Relocation

Growing or relocating a container must preserve ownership relationships.

Core may internally represent a borrow as:

```text
Borrow {
    owner = container
    element = index/key
    generation = backing_generation
}
```

If backing storage remains stable:

```text
lower to raw/native pointer
```

If backing moves but logical element identity remains valid:

```text
re-resolve through container/index
```

If lifetime remains unresolved:

```text
preserve dynamic EC borrow protection
```

Copying backing storage must not duplicate ownership accidentally.

---

# 16. Multithreading

Thread sharing does not imply shared ownership.

## Thread-local

```text
Thread A Estate owns X
```

No atomic ownership state is required.

## Cross-thread borrow

```text
Thread A Estate owns X
Thread B borrows X
```

If Core proves the lifetime statically:

```text
ordinary synchronized access
```

If the borrow lifetime is dynamic:

```text
atomic EC borrow/lifetime guard
```

Ownership remains unique.

## Cross-thread ownership move

```text
Thread A owns X
-> synchronized transfer
Thread B owns X
```

Thread A no longer owns X after the transfer.

Synchronization semantics and memory ownership are separate compiler concerns.

---

# 17. Common Lifetime Ancestors

If borrowers exist in incomparable lifetimes:

```text
ThreadEstate A
ThreadEstate B
```

Core should seek the nearest common lifetime ancestor:

```text
ProcessEstate
```

and promote the Entity or minimal Estate there.

Both threads then borrow from the same unique owner.

No shared ownership is required.

---

# 18. Deferred / State-Machine Ownership

Deferred work is modeled through ownership generations.

Example:

```text
Generation G
    owns retained batch

callback borrows G

G terminates

Generation G+1 installed
```

A captured borrow of G must never silently become a borrow of G+1 simply because both occupy the same owner slot.

Core should track:

- generation identity;
- owner identity;
- borrow endpoints;
- terminal cleanup;
- reentrant replacement.

Solved generations lower to deterministic native cleanup.

Unresolved generations may use dynamic EC lifetime guards.

---

# 19. Cleanup

Cleanup is deterministic.

Entities may be destroyed:

- at lexical lifetime end;
- when their container is destroyed;
- when an Estate is destroyed;
- on ownership replacement;
- after ownership move;
- at terminal state-machine transitions;
- at Core-inferred final lifetime boundary.

Borrow cycles do not create ownership cycles.

Since ownership remains hierarchical, cycle tracing is not required for memory reclamation.

---

# 20. Runtime Cost Target

## Fully solved

```text
native pointer/value
native move
native borrow
native cleanup
```

Ownership runtime cost:

```text
zero
```

## Dynamically guarded borrow

```text
one owner
+
temporary lifetime/borrow guard
```

No owner count.

## Dynamic ownership move

```text
one owner
+
runtime ownership handoff
```

Still no RC.

---

# 21. Kite IR Engine Integration

MECC OG should primarily exist as a Kite IR ownership synthesis pass.

Compiler-visible concepts may include:

```text
Entity
OwnerSocket
BorrowSocket
OwnerRegion
Estate
MoveOwnership
CopyEntity
PromoteOwnership
SplitEstate
BorrowGeneration
CleanupObligation
```

Kite solves these relationships before lowering.

For solved code, LLVM should see only ordinary native operations.

EC abstractions should survive lowering only where a dynamic borrow or ownership handoff genuinely remains.

---

# 22. Source-Language Philosophy

Clyth should remain C-like.

The programmer should not normally write Rust-style ownership syntax.

The programmer writes:

```clyth
Foo* foo = new Foo();
items.push(foo);
process(foo);
```

Kite determines:

```text
who owns foo
which accesses borrow foo
whether ownership must move
whether an Estate must be split/promoted
where cleanup belongs
```

The compiler performs the ownership engineering.

---

# 23. Relationship to MECC 1.x

MECC 1.x remains historically valuable as a compiler memory-management experiment.

It contributed:

- ownership analysis;
- effect summaries;
- lifetime inference;
- generation tracking;
- exception cleanup;
- container ownership proofs;
- callback/deferred lifetime analysis.

MECC OG reuses those compiler lessons but does not retain reference-counted Estate ownership.

If MECC OG proves successful, MECC 1.x becomes a documented development milestone rather than the production ownership architecture.

---

# 24. Core Design Principle

> One Entity, one owner.

> Containers and Estates own data.

> Everything else borrows.

> Ownership moves or promotes when lifetime requires it.

> Dynamic uncertainty delays cleanup, it does not create another owner.

> Kite proves the relationship, then erases the bookkeeping.

> Reference counting is never required.