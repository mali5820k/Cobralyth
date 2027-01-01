# LAEC-OG and the limits of sharing

LAEC-OG is Kite’s Lifetime-Aware Entanglement & Cleanup — Ownership Graph. To decide whether a read is valid, follow the binding that reached it on each continuing path. Identify the object, any field or element it borrows, and the operation that owes cleanup. An early return contributes cleanup but never reaches a subsequent read. A loop adds another incoming path. A handler sees every throw of the caught type that can reach it.

Run `clyth new ownership`. For these examples, set `Build.ModuleSemantics` to `"share-by-default"` in `ownership/project.json`. Expect warning `CLY3302`. A new project otherwise copies. Replace `main.clyth` in the project, then run `clyth build && ./app` there. Success is exit status 0. Use the v1.1.0 source build described in [the build guide](README.md) for the latest examples. The [qualification matrix](architecture/SHARING-QUALIFICATION.md) links the regression tests. From the repository root, run `python3 -B compiler/development/architecture/check-release-examples.py dist/clyth-1.1.0/bin/clyth` to check these examples.

## Where sharing differs from Java

In a share-by-default project, two names can refer to one object. Changing a field through either name changes the object. Reassigning a name changes what that name refers to. Kite must also establish who will release each object on every exit, including a failed construction.

Try this in that sharing project. The program returns zero when the saved box still holds 12 and the replacement holds 51.

```clyth
struct Box { int32 value; }

int32 main() {
    Box current = new Box();
    current.value = 12;
    Box saved = current;
    current = new Box();
    current.value = 51;
    if (saved.value != 12 || current.value != 51) { return 1; }
    return 0;
}
```

The original box can stay in its existing storage. The new box gets separate storage. The assignment commits when construction succeeds. An explicit clear before the assignment is unnecessary here. It can change what remains live if construction throws.

### Clear a name while another name survives

This is the difference between clearing a name and destroying an object. In a sharing project, the last name below still reaches the original meter after both earlier names are cleared.

```clyth
int32 drops = 0;
struct Meter {
    int32 count;
    void on_free() { drops = drops + 1; }
}
int32 read() {
    Meter first = new Meter();
    first.count = 18;
    Meter active = first;
    Meter saved = active;
    active = null;
    first = null;
    if (drops != 0) { return 1; }
    saved.count = saved.count + 3;
    return saved.count;
}
int32 main() {
    if (read() != 21 || drops != 1) { return 2; }
    return 0;
}
```

| After this statement | Names that still refer to the meter | Destructor calls so far |
|---|---|---:|
| `Meter saved = active;` | `first`, `active`, `saved` | 0 |
| `active = null;` | `first`, `saved` | 0 |
| `first = null;` | `saved` | 0 |
| `saved.count = saved.count + 3;` | `saved` sees 21 | 0 |
| `read()` returns to `main` | None | 1 |

Try `Meter active = view first;` and `Meter saved = view active;`, or use `view<Meter>` for both declarations. The same checks pass in a sharing project. In a copying project both explicit spellings fail with `CLY2101` at the write through `saved`. There the borrow ends when the owner is cleared. Ordinary copy-mode assignment would request an independent value for a copyable type, so it would test a different behavior.

The counter is application code used to check the result. Kite does not need a counter in the generated program to decide when to reclaim the meter.

### What Kite carries across scopes

The v1.1.0 compiler applies [these ownership rules](../frontend/ownership.clyth) across the following boundaries. In a share-mode project the three declarations `Box saved = current;`, `Box saved = view current;` and `view<Box> saved = current;` can all preserve the same whole object. An explicit view in a copy-mode project does not extend the owner's lifetime.

#### A factory can replace a name while the previous object stays live

```clyth
struct Box { int32 value; }

Box makeBox(int32 n) {
    Box result = new Box();
    result.value = n;
    return result.transfer();
}

int32 main() {
    Box current = makeBox(12);
    Box saved = current;
    current = makeBox(51);
    saved.value = 14;
    if (saved.value != 14 || current.value != 51) { return 1; }
    return 0;
}
```

Kite requires an owned result in a distinct caller-provided slot. This rule covers direct functions with no arguments or integer and boolean arguments, including compiled imports. It excludes borrowed results, records containing views, and calls that could take the original owner as an argument. The assignment commits only after the new result is ready. If construction fails, the partial result is cleaned up and the original still has its previous cleanup obligation. A successful replacement cannot redirect an existing alias to the new object.

#### Follow the object selected on each branch

```clyth
struct Box { int32 value; }

int32 read(bool useSecond) {
    Box a = new Box();
    a.value = 7;
    Box b = new Box();
    b.value = 35;
    Box chosen = a;
    if (useSecond) {
        chosen = b;
        b = new Box();
        b.value = 90;
    }
    return chosen.value;
}

int32 main() {
    if (read(false) != 7 || read(true) != 35) { return 1; }
    return 0;
}
```

On the true edge, `chosen` still denotes the original second box. On the false edge, it denotes the first. The merged address uses that same choice. Two names with the same ordered incoming addresses at this join can reuse one compiler value. Swapping those addresses changes the answer even though the set of possible objects is identical. Cleanup follows the objects on each incoming path. A clear on just one path can leave an earlier cleanup due only on the other path.

#### What changes at a deeper boundary

| Boundary | What Kite can carry through | Where the proof stops |
|---|---|---|
| Inner branch | A scalar record can survive the block when its address and cleanup are both known, including the destructor example below. | The name still goes out of scope. Returning a view to this local fails with `CLY2103`. Preserving bytes alone cannot postpone an arbitrary resource close. |
| Loop | An isolated record factory may renew the unselected owner. A renewed selection can be borrowed again before the next read. The loop analysis checks incoming, continuing and exiting paths. | If several iterations must coexist, Kite needs separate slots or a proved region. The unsupported placement below gives `CLY1000`. An actual stale read can give `CLY2101`. |
| Callback | A checked synchronous `preserves_backing` callback with one or two named arguments can sit between related conditionals. It may edit scalar fields. The proof covers every argument, including repeated inputs. | A clear through a second name can end the first name's element borrow. A false guarantee is rejected. A bodyless or unverified function does not acquire that guarantee automatically. |

The generated program still makes the choices that depend on its inputs. Kite decides ahead of time which address to use and which cleanup belongs on each exit. The compiler's origin and placement tables stay in the compiler.

See the [combined example and negative controls](architecture/scope-proof.py), [imported factories](architecture/frame-reader/conditional-factory.py), [destruction-order tests](architecture/shared-branch-release.py) and [predicate truth tables](architecture/workloads/sharing-limits.py). The combined example picks the value 3, 5 or 7 at different depths. A separately compiled callback sets an element to 21, then three writes through a second name produce 66, 68 or 70. Clearing the vector before those writes makes the element read invalid.

### Cases where longer storage alone cannot help

- Reading a cleared name is different from reading a surviving alias. `current = null;` followed by `current.value` fails with `CLY2103`.
- Taking an element view, calling `rows.clear()` and then reading that view fails with `CLY2101`. The element's lifetime has ended even if the collection keeps its buffer. Java can keep a separately allocated object alive after removal. Preserving that behavior would require a different element ownership contract. Transfer the element out first when it must survive independently.
- A view cannot outlive an arena reset or the destruction of its backing owner. Keeping the bytes allocated does not preserve a closed file or socket. Extending storage also cannot make concurrent writes safe.

### Where runtime cooperation becomes necessary

Kite can plan a common lifetime for a batch with a known end, even if the batch size is known only at runtime. The allocator still obtains blocks and releases them. The lifetime proof itself needs no per-reference bookkeeping.

Consider a cache and a callback that can both retain the same object for an arbitrary duration. Either may discard its reference first. If the language promises to accept every such program and reclaim storage automatically once nobody can use it, the compiler needs additional information. Options include a verified end-of-use protocol, an explicit owner with a bounded region, or runtime tracking of ownership or reachability. A region may retain memory longer than necessary. Cycles do not by themselves require tracing when every member shares a proven lifetime.

Java allows collection of unreachable objects without promising prompt destruction. Clyth v1.1.0 instead rejects uses for which it cannot prove a valid lifetime and cleanup plan. It does not insert a hidden copy or a garbage collector to resolve them.

## When local names outlive a block

A name can leave scope before the object it denoted is ready for cleanup. Here the inner object has an observable destructor. The test writes through a second name and records the order in which the values are destroyed.

```clyth
int32 trace = 0;
struct Box {
    int32 n;
    void on_free() { trace = 10 * trace + this.n; }
}

int32 read(bool chooseInner) {
    Box outer = new Box();
    outer.n = 1;
    Box selected = outer;
    if (chooseInner) {
        Box inner = new Box();
        inner.n = 2;
        selected = inner;
    }
    if (trace != 0) { return 99; }
    Box saved = selected;
    saved.n = saved.n + 3;
    return selected.n;
}

int32 main() {
    if (read(false) != 4 || trace != 4) { return 1; }
    trace = 0;
    if (read(true) != 5 || trace != 51) { return 2; }
    return 0;
}
```

| Input | After the branch | Write through `saved` | Cleanup on return |
|---|---|---|---|
| `false` | `selected` denotes `outer` | 1 becomes 4 | Drop 4 once |
| `true` | `selected` denotes the inner box | 2 becomes 5 | Drop 5, then the original 1 |

The check for a zero trace immediately after the branch catches an early destructor. The final checks catch missed and duplicate cleanup. Kite can extend the scalar record here because it can preserve its address and carry a specific cleanup obligation out of the branch. A path that leaves before publishing the selected value must clean up what it acquired on that path. The rule does not authorize postponing a file close or returning a view of this local object.

## When two loop iterations must coexist

Suppose a loop keeps the first reading and one chosen reading. A compiler that reuses one slot for every iteration would make the two names agree even when they were assigned on different trips. This program detects that error by writing through just one name.

```clyth
struct Box { int32 n; }

int32 read(int32 choice) {
    Box a = new Box();
    a.n = 1;
    Box b = new Box();
    b.n = 2;
    Box left = a;
    Box right = b;
    int32 i = 0;
    while (i < 4) {
        i = i + 1;
        Box x = new Box();
        x.n = i;
        if (i == choice) { left = x; }
        if (i == 1) { right = x; }
    }
    left.n = 9;
    return left.n * 10 + right.n;
}

int32 main() {
    if (read(1) != 99) { return 1; }
    if (read(4) != 91) { return 2; }
    if (read(0) != 91) { return 3; }
    return 0;
}
```

| Call | Object selected by `left` | Object selected by `right` | Result |
|---|---|---|---|
| `read(1)` | First iteration | First iteration | 99. The edit is visible through both names. |
| `read(4)` | Fourth iteration | First iteration | 91. The first reading remains 1. |
| `read(0)` | Original `a` | First iteration | 91. No iteration selected a new left object. |

**Try a longer run.** Replace `while (i < 4)` with `while (i < 65)`. The result still depends on which iteration each name selected. The way Kite provides storage changes.

For a short loop with a zero-based counter, unit increments and a literal bound up to 64, Kite can reserve separate frame addresses. When that plan does not apply, Kite checks how many objects can still be reached at the next loop test. Two surviving names need at most two live objects from this creation site, even if the loop runs thousands of times. A third slot lets construction finish before either name changes. The initial objects stay separate. Selecting a free slot costs a bounded amount of work per iteration. There is no table of outstanding borrows.

### What the compiler tries, in order

1. Reuse an existing owner that covers every use.
2. Keep a proven local object alive for its surviving names.
3. Put the required cleanup on the branch or loop edges that change ownership together.
4. For independent updates, construct into an unused slot. Publish the new address only on success. A skipped assignment leaves the previous selection intact. An unselected temporary still needs cleanup.
5. For overlapping generations like `read(4)`, reserve distinct storage when the compiler can bound it and prove the destruction rules.
6. Reject the program when any reachable use lacks live backing or any exit lacks an unambiguous cleanup plan.

The analysis runs at compile time. A program can still need to choose an address, branch to a destructor, reserve storage or handle allocation failure. These operations do real work. They do not search a registry of live references.

## A factory can throw on either side of assignment

The same handler can run after two different events. An exception in `load` leaves the caller's binding untouched. An exception after the assignment sees the new object. The saved name still denotes the original row in this share-by-default example.

```clyth
exception Load { Failed }
int32 drops = 0;
struct Row {
    int32 value;
    void on_free() { drops = drops + 1; }
}

Row load(bool fail) {
    Row fresh = new Row();
    fresh.value = 40;
    if (fail) { raise Load.Failed("before"); }
    return fresh;
}

int32 refresh(bool fail) {
    Row current = new Row();
    current.value = 6;
    Row prior = current;
    try {
        current = load(fail);
        raise Load.Failed("after");
    } catch (Load.Failed error) {
        if (prior.value != 6) { return 1; }
        if (fail) {
            if (drops != 1) { return 2; }
        } else {
            if (drops != 0) { return 3; }
        }
        prior.value = 7;
        return current.value;
    }
}

int32 main() {
    if (refresh(true) != 7 || drops != 2) { return 1; }
    drops = 0;
    if (refresh(false) != 40 || drops != 2) { return 2; }
    return 0;
}
```

| Where the exception occurs | Objects in the handler | After `prior.value = 7` | Cleanup |
|---|---|---|---|
| During `load(true)` | Both names denote the original 6 | `current.value` is 7 | The factory already dropped 40. The caller drops 7 on exit. |
| After `load(false)` returns | `prior` denotes 6 and `current` denotes 40 | `current.value` is 40 | Both objects are still live at handler entry. Each is released once on exit. |

The simplest way to test a shared reference is to write through it. Reading 6 through `prior` alone would also work if the compiler secretly copied the original. Reading `current` after the write distinguishes those behaviors. Checking the counter in the handler also distinguishes the two cleanup schedules.

A collection element has a different contract. If `clear()` can run before an exception of the caught type, the handler cannot assume the old element still exists. Giving the vector another name cannot preserve an element that the program explicitly removed.

## When the available storage matters

Put each program in `main.clyth` in an experimental sharing project. The first two should exit successfully. The third loses its backing and must fail at compile time.

### Two surviving names after 65 iterations

```clyth
struct Box { int32 n; }

int32 read(int32 choice) {
    Box a = new Box();
    Box b = new Box();
    Box left = a;
    Box right = b;
    int32 i = 0;
    while (i < 65) {
        i = i + 1;
        Box x = new Box();
        x.n = i;
        if (i == choice) { left = x; }
        if (i == 1) { right = x; }
    }
    return left.n + right.n;
}

int32 main() { return read(65) - 66; }
```

`read(65)` returns 66. The last left value is 65 and the right value is still 1. The same placement rule supports a runtime trip count when Kite proves these two names bound the surviving set. A third escaping name or a destructor with observable timing requires a separate proof.

### Replacing a field while an earlier object is still needed

This example reduces a request-handling problem to one record. The caller wants to keep the original packet, choose the current packet and then replace the current packet’s entire vector.

```clyth
struct Packet {
    Vector<int32> values;
}

Packet fresh() {
    Packet next = new Packet();
    next.values.push(20);
    return next;
}

int32 edit(bool replace) {
    Packet current = new Packet();
    current.values.push(10);
    Packet earlier = current;
    if (replace) { current = fresh(); }
    Vector<int32> incoming = [30];
    current.values = incoming;
    return earlier.values[0];
}

int32 main() {
    if (edit(true) != 10 || edit(false) != 30) { return 1; }
    return 0;
}
```

| Path | Which packet does `earlier` name? | Which packet gets the new vector? | Intended result |
|---|---|---|---:|
| `replace` is true | Original | New | 10 |
| `replace` is false | Original | Original | 30 |

The field write follows the current receiver. On the true path it destroys the new packet’s vector holding 20. On the false path it destroys the original vector holding 10. Both packets remain valid for as long as they have owners. The assignment can invalidate a view of the **old vector** without invalidating a name for the **packet**.

Compare two edits that ask for different results.

- If you only need to edit the first number, replace the two lines starting with `Vector<int32> incoming` and `current.values =` with `current.values[0] = 30;`. Both checks pass. This updates the existing vector, so any other view into it observes an edit.
- If you need the new vector but only care about the current packet, keep the replacement, return `current.values[0]` and change the expected result for `edit(true)` to 30. Both checks pass. This version no longer reads the original packet after replacement.

For a stronger test, add `Vector<int32> seen = current.values;` just before declaring `earlier`. After the field write, insert `if (replace) { return seen[0]; }`. That read is safe because the replacement went to the new packet. Flip the guard to `!replace` and the read reaches a destroyed vector. Kite rejects that case with `CLY2101`.

### A removed element

```clyth
struct Row { int32 value; }

int32 main() {
    Vector<Row> rows = new Vector<Row>();
    Row first = new Row();
    first.value = 7;
    rows.push(first);
    Row saved = rows[0];
    rows.clear();
    return saved.value;
}
```

Here the program itself ends the lifetime of the row. The diagnostic `CLY2101` identifies `saved`. An explicit `view` cannot change this result. If the intent is a snapshot, read `int32 value = saved.value;` before clearing and return `value`. If the intent is to edit the original row later, keep it alive until the edit is done.

## A callback stored with its receiver

An event registration can retain a borrowed receiver and a separate context when Kite knows both origins and can check the target. The function receives the current values on each invocation.

```clyth
struct Box { int32 n; }
struct Step { int32 delta; }

struct Action {
    view<Box> receiver;
    view<Step> state;
    void(view<Box>, view<Step>) preserves_backing fire;
    constructor(view<Box> target, view<Step> context,
                void(view<Box>, view<Step>) preserves_backing fn) {
        this.receiver = target;
        this.state = context;
        this.fire = fn;
    }
}

void advance(view<Box> target, view<Step> context) {
    target.n = target.n + context.delta;
    context.delta = context.delta + 1;
}

int32 main() {
    Box box = new Box();
    box.n = 1;
    Step step = new Step();
    step.delta = 2;
    Action saved = new Action(box, step, advance);
    saved.fire();
    if (box.n != 3 || step.delta != 3) { return 1; }
    step.delta = 4;
    saved.fire();
    if (box.n != 7 || step.delta != 5) { return 2; }
    return 0;
}
```

The first invocation adds 2. The second uses the edited 4. The function can mutate scalar fields while preserving the backing objects. If the context is destroyed before the next invocation, the registration can no longer call the function. Inserting `step = null;` immediately before the second `saved.fire();` makes the call fail with `CLY2101`. This checked receiver pattern does not allow an arbitrary synchronous vector callback to escape, or a borrowed registration to outlive its local receiver.
