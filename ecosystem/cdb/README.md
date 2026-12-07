# CDB development kit

CDB records and inspects semantic observations from native Clyth programs. The engine, command-line reader, graphical client and recorded applications compile with the public self-hosted SDK. The library is opt-in. Applications choose their capture points and logical IDs. Normal Clyth compilations incur no recording cost.

From the repository root:

```sh
./ecosystem/cdb/build.sh
python3 -B ecosystem/cdb/tests/check.py .build/cdb
cd .build/cdb
./ledger baseline.cdbt 42
./cdb timeline baseline.cdbt
./cdb break baseline.cdbt ledger.clyth 27
./cdb back baseline.cdbt 8
./cdb stack baseline.cdbt 5 1
./cdb get baseline.cdbt 8 1 accountView
./cdb object baseline.cdbt 9 1
./cdb session baseline.cdbt 8 ledger.clyth 27 bookmark.cdbs
./cdb resume baseline.cdbt bookmark.cdbs
```

In the example, step 7 transfers the account into a new owning binding. At step 8 the existing view still refers to the live account. Step 9 destroys the owner. Inspect the same view or object at either step to see the change. `where`, `next` and `back` address zero-based steps. `break` and `rbreak` search for the next or previous observation with the requested file and one-based source line. A source query that has no recorded hit returns status 3.

## Live execution and replay

Run `./live live.cdbt` in the build directory to pause the running native application at its instrumented source line. Enter `s` to advance to the next observation, `c` to continue to the next matching breakpoint, or `q` to ask the application to finish and save. The application controls cleanup and trace persistence. Inspect its resulting recording with the same CLI. Unobserved source statements and arbitrary machine instructions have no corresponding semantic step.

Create a branch of the deterministic ledger recording from the build directory:

```sh
../../ecosystem/cdb/branch.sh ./cdb ./ledger baseline.cdbt 3 73 branch.cdbt
./cdb get branch.cdbt 8 1 endingBalance
```

The original input at step 3 was 42. The instrumented application reruns from the beginning, compares each preceding event and enforces the selected input's location and identity. The engine then accepts the substituted value. An independent check compares both recordings before publication. The wrapper publishes to a fresh destination and retains the original. A general application must capture and replay its own external inputs, time and scheduling decisions if they affect the prefix. Deliberate external side effects need an application-level replay strategy. A trace file never selects a program to execute. The caller explicitly supplies the recorder.

`./workers workers.cdbt` runs two native Clythroutines. Each collects its local samples and returns them by join. The application merges those samples into two logical thread histories in a reproducible order. This ordering describes the merge and per-worker observations. It cannot establish the wall-clock interleaving of native instructions.

## Clients and capture

- Build `engine/` as module `cdb` and pass `--module cdb=/path/to/cdb.cmod` to clients. `CdbTrace.record` accepts a typed `CdbEvent`. `event`, `find`, `cdbBindingStep`, `cdbObjectStep` and `cdbStack` expose the same data to a CLI, GUI or future DAP adapter.
- The `cdb-gui` client consumes the native Clyth GUI module. Run the musl-compatible raylib/raygui host as `graphics -- ./cdb-gui baseline.cdbt ledger.clyth 27`. It supports forward and reverse breakpoint searches, frame-aware step-over/out, and paged Timeline, Threads, Locals, Stack and Lifetime panels. Click a binding or object row to move to its recorded step. The host supplies a bidirectional frame/control stream. Feeding its binary output to a terminal does not open a window.
- `native-debug.sh PROGRAM [ARG ...]` opens the caller's local GDB with the selected executable. Native registers, threads, machine addresses and instructions belong to that external backend. It requires the host to permit tracing its own child. The qualified SDK emits optimized, stripped executables without Clyth DWARF. Semantic source witnesses, logical object identities, selected memory bytes and worker IDs are provided by the instrumented program.
- `cdb verify TRACE` validates imported CDBT structure and lifecycle. `cdb export TRACE DEST` encodes the validated events into the destination. Supply a distinct disposable destination for direct exports. `cdb session` records one cursor and source breakpoint bound to a content fingerprint. `cdb resume` requires the matching trace. Keep both files to transport an inspection session.

## Wire contracts

All integers use little-endian byte order. CDBT begins with the ASCII bytes `CDBT`, byte version 1 and a four-byte event count. Each event has a one-byte kind followed by six nonnegative 31-bit integers in four-byte fields (thread, frame, object, transfer destination frame, line, column), then three length-prefixed counted byte strings (source, name, value). String prefixes use the same four-byte integer format. `enter, leave, local, own, borrow, move, destroy, input, bytes, line` have tags 1 through 10 respectively. Trace limits are 16 MiB total, 262,144 events and 1 MiB per text field. A capture failure leaves the previous event prefix committed. Trace and session files are developer artifacts and can contain application data.

Logical thread, frame and object IDs start at 1. A new frame gets the next unused frame ID and becomes its thread's active frame. Only the active frame can generate an event on that thread. A transfer names a live destination frame and requires the actor to own its object. A frame must discharge recorded owners before leaving. A borrow retains the logical identity after a transfer; recorded destruction invalidates the backing. Invalid or truncated files are rejected before an inspection client receives their contents. Scope-complete traces are optional, so recording can stop while a frame is active. The recorder validates reported transitions but cannot independently prove that an application reported all of its state. Record distinct frame IDs for distinct variable scopes when the same name would otherwise be ambiguous. A shared mutable recorder requires a user-supplied serialization boundary; worker-local buffers avoid that requirement.

CDBS begins with `CDBS`, byte version 1, an eight-byte seed-zero RapidHash of the exported trace, cursor and breakpoint line (four bytes each), then a counted source string of up to 4,096 bytes. The fingerprint detects accidental trace mismatches and does not authenticate content or establish publisher identity.

## Provenance and limits

Original engine and client implementations use the repository MIT license. The October 21 CDB skeleton supplied the project requirements and vocabulary. Its pre-release source, JSON-like wire design and Estate model are outside this implementation. The archive inspected for the design review had SHA-256 `cc33a35e05eaee260776683e1a2f513348a6512a5a981451c41e6a415ec67d26`. The current library uses production Clyth values, views, transfers and deterministic cleanup. Ship each embedded SDK-generated license companion with its executable or module. The graphical host has separate raylib/raygui and native dependency notices. GDB is supplied by the user.

This kit does not capture arbitrary CPU memory, automatically instrument every Clyth expression, reconstruct missing locals, undo machine execution, or reproduce uncontrolled external effects. DAP and a full-screen terminal frontend remain future work. The current CLI and graphical client use the same engine and trace data.

For breakpoints in an ordinary Clyth application and inspection of selected scalar locals in the native process, build a [DWARF debug companion](dwarf/README.md). Semantic replay uses the capture interface described above.


## Compare recordings and inspect ownership

```sh
cd .build/cdb
./ledger ledger.cdbt 42
./cdb locals ledger.cdbt 8 1
./cdb lifetime ledger.cdbt 9 1
./cdb over ledger.cdbt 3
./cdb out ledger.cdbt 5
./tape first.cdbt
./tape replay.cdbt '' first.cdbt
./cdb diff first.cdbt replay.cdbt
../../ecosystem/cdb/branch.sh ./cdb ./tape first.cdbt 1 8 changed.cdbt
./cdb verify-tape first.cdbt 1 8 changed.cdbt
./cdb diff first.cdbt changed.cdbt
```

`locals` enumerates the newest binding of each recorded name in a live lexical frame. `lifetime` includes every recorded acquisition, view, move and destruction for one logical object up to the cursor. The graphical client exposes the same queries in paged, clickable lists. Step over skips nested frames and other threads. Step out seeks the next recorded observation in a caller. Use `line-next`, `line-back`, `line-over` and `line-out` to navigate source stops on the selected thread; an optional final thread ID selects a different thread at that same cursor. `cdb threads TRACE STEP` lists the active recorded calls, one per thread. In the GUI, Stack selects a caller for local inspection without moving the timeline cursor. `diff` prints the first disagreement (including a trace ending early) and returns status 3 for different recordings.

Applications using `CdbReplay` obtain external input values from the recorded tape. Exact replay verifies the whole observation sequence. A branch may change its post-input control flow while continuing to consume the same input sites in the same order. Each site checks thread, frame, source location and name. `verify-tape` independently checks this stricter contract. A branch of a scope-complete recording must close its recorded frames. In the tape example the changed first input introduces an extra event, the latter input still supplies 7, and the branch computes 15. Side effects outside semantic recording remain the responsibility of the application.

The native CLI and engine have no graphics dependency. Use `CLYTHC=/absolute/path/to/clythc ./ecosystem/cdb/build.sh OUTPUT` to reproduce the production SDK candidates and their accompanying notices. The raylib/raygui renderer and GDB host tools have separate installation requirements.

## Install the independent source packages

The CDB engine, command-line reader, graphical reader and Clyth GUI module have separate version 0.1.0 source packages. The native readers work with CDBT v1. From a local release registry, build them using a Clyth V1.0.0 SDK and clythp 0.2.0 or newer. Each installation below gets its own exact lock.

```sh
clythp --registry "$REGISTRY" lock cdb_cli@0.1.0 -o cli.lock
clythp --registry "$REGISTRY" sync cli.lock --dest cli-sources
clythp --registry "$REGISTRY" lock cdb_gui@0.1.0 -o gui.lock
clythp --registry "$REGISTRY" sync gui.lock --dest gui-sources
clythc build-module cli-sources/current/cdb@0.1.0 --name cdb -o cdb.cmod
clythc build cli-sources/current/cdb_cli@0.1.0 --module cdb=cdb.cmod -o cdb
clythc build-module gui-sources/current/gui@0.1.0 --name gui -o gui.cmod
clythc build gui-sources/current/cdb_gui@0.1.0 --module cdb=cdb.cmod --module gui=gui.cmod -o cdb-gui
```

The installed engine package also includes the ledger recorder, branching helper and DWARF capture tools. Invoke shell resources with Bash and Python resources with Python 3.11 or newer. The optional musl desktop renderer has its own archive and upstream notices.

The `cdb_fingerprint@0.1.0` application uses the CDB and SHA-256 libraries. It records a file's counted bytes, hashes them, transfers the hash context to a new owner and records destruction. Its recording contains the file contents. Replaying it uses those bytes after the input file has been removed. In the following commands, the input step is 3 and the digest is visible at step 9.

```sh
clythp --registry "$REGISTRY" lock cdb_fingerprint@0.1.0 -o fingerprint.lock
clythp --registry "$REGISTRY" sync fingerprint.lock --dest fingerprint-sources
src=fingerprint-sources/current
clythc build-module "$src/sha256@0.1.0" --name sha256 -o sha256.cmod
clythc build "$src/cdb_fingerprint@0.1.0" --module cdb=cdb.cmod --module sha256=sha256.cmod -o fingerprint
./fingerprint original.cdbt /path/to/input
./fingerprint replay.cdbt '' original.cdbt
./cdb diff original.cdbt replay.cdbt
bash "$src/cdb@0.1.0/branch.sh" ./cdb ./fingerprint original.cdbt 3 changed branch.cdbt
./cdb get branch.cdbt 9 1 sha256
./cdb lifetime branch.cdbt 10 1
```
