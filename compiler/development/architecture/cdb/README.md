# CDB for Linux x86-64 and ARM64

Run `uname -m` on the target. Copy `cdb-linux-x86_64` for x86-64 or `cdb-linux-aarch64` for ARM64. Build the application with the matching Linux SDK for that CPU. In the commands below, substitute `cdb-linux-aarch64` on ARM64. The desktop and optimized symbol helpers are x86-64 SDK tools. Keep the license and notices when redistributing it. On the SDK machine, build the included invoice program.

```sh
clyth build --debug native.clyth -o quote
```

Copy `quote` to the target alongside the debugger. On that machine, use a directory where `invoice.cdbt` does not exist yet.

```sh
chmod +x cdb-linux-x86_64
./cdb-linux-x86_64 --record invoice.cdbt run ./quote
```

The prompt opens before the program starts. Type these commands.

```text
files
show native.clyth:4-7
breakpoint add invoice native.clyth:6
breakpoints
variable add subtotal
variable add price (units * unitPrice)
variable --cond_stop add dueNow if (due == 950)
start
threads
thread switch main
show units
thread switch current
stack
variables
breakpoint rm invoice
resume
show due
variable rm dueNow
resume
```

Use `thread switch 2` to select a worker by its displayed number. `thread switch current` returns to the thread at the stop. Other threads show last observations. In the terminal panels press **3**, choose a thread and press **Enter**.

Expect a subtotal of 825, a total of 950 and a successful exit. Removing the condition keeps it from firing again in the caller. Use `./cdb-linux-x86_64 replay invoice.cdbt` for playback, or `./cdb-linux-x86_64 --tui run ./quote` to use the live terminal panels.

The target needs Linux procfs and local socket pairs. The application and recording normally contain source text and recorded values. Store both privately. Use `--no-source` when building to omit the listing. The application receives end of file on standard input. The debugger stops at prepared statements in the project sources and inspects captured scalar values. Playback moves between observations without undoing program actions. Use the full SDK workshop for desktop controls and optimized symbol lookup.

Multi-file projects can use `sources.txt` with unique basenames. Use `files` to list sources and `show item.price` for a captured scalar field. This build supports native Clyth programs prepared with the matching SDK.

In a debug build, try `show order.customer.id` after assigning a new child to a local record. Use `show order` to expand the visible scalar fields, including nested records. CDB also follows simple aliases and borrowed record parameters. Each path must pass compiler checks. After an ownership change or an unproved call a path can disappear.

For a local `Vector<int32> scores = [20];`, use `show scores`, `show scores.size` or `show scores[0]`. CDB records the current length and up to 64 elements per vector within the shared stop budget. A stop before an append shows the old length. Step over it to see the new length. An empty vector has no element entries. A live worker loan hides the vector until the join. Replay reads the values captured at the stop.

Use `inspect order` at a live stop to expand the current object. A path can include a private field, an owned child or a collection index. For example, `inspect order.items[70].price` reads a price even if it falls outside the recorded preview. Use `inspect this` inside a method. The command follows initialized values and never invokes a getter. In a numeric map, `table[0].key` and `table[0].value` describe the first occupied entry in storage order. The index is a display position and can change after insertion or removal.

A fresh debug build can describe concrete generics such as `Box<int32>` and `Crate<Vector<int32>>`. Track a private field with `variable add balance order.balance`. Values marked `live` follow reassignment of the tracked name at the current stop. If the old owner is released and its alias expires, CDB reports the alias as unavailable. Historical stops, inactive threads and conditions use only the observations recorded for them.

Rebuild your debug application with the current SDK when a name can refer to one of several live objects. CDB reads the current slot after a conditional replacement. You can inspect standard string lists, sets and maps. Inline map records require known storage widths.

Use `inspect rows` for a map of vectors or `inspect rows[0].value[1]` for the second item of the first occupied row. For record keys, CDB follows the compiler’s storage metadata and reads fields without running application methods. Key order can change after insertion.

The compiler emits type descriptions and per-statement roots in debug builds. LLVM determines each field offset. The target formats the reporting thread’s current values when you pause. The live expansion has a 16 MiB transport budget, a 2,047-byte path limit and a nesting limit of 128. Unsupported layouts appear as opaque. The current collection support covers dense vectors, vectors of ordinary records, and plain numeric lists, maps and sets. Unknown foreign layouts, objects without a live root and arbitrary addresses are unavailable. A debug build can expose private fields and source text. Only share it with people authorized to see that data.

Recordings keep the compact 512-word preview. Use `show` when viewing history. To record a specific later index, build with `--line 45 --watch '45:scores[249]'` and substitute the statement where your vector is live. A build with explicit watches captures only the requested selection. When inserting a stop would change an optimized loop, the automatic builder can omit the loop stops and report their line numbers. It still requires equivalent LLVM for the application.

Use `show total` and `locals` for signed or unsigned integers up to 64 bits. Use checked 64-bit expressions such as `show order.team.site.id + 5`. An out-of-range integer result or integer division by zero is reported at the prompt.

To step into a compiled module, supply its matching source on the build machine.

```sh
clyth build-module prices.clyth --name prices -o prices.cmod
clyth build --debug cart.clyth --module prices=prices.cmod --debug-module prices=prices.clyth -o cart
```

At the call site, use `step into`, `step over` and `step out`. The build verifies the archive before preparing the imported statements. Once built, the program and this debugger are sufficient. The GUI requires the SDK and is distributed separately from this standalone executable.

In a session started with `run`, all threads pause at the prompt. Select another thread to see its last observation. A request to pause takes effect at a prepared source location.

## Attach to a running debug program

Build your program with the matching SDK. In the terminal where the program will run, use the following commands for a long-running application.

```sh
clyth build --debug --attachable main.clyth -o app
./app &
echo $!
```

Run `cdb attach PID` as the same user. Only use this option on a trusted account. Other programs running under your user account can also request access. To run without a listener, set `CLYTH_CDB_ATTACH=0` at launch. For a normal debug build, you can also opt in for one run with `CLYTH_CDB_ATTACH=1`.

To attach from the x86-64 SDK desktop, run `cdb-desktop attach PID` with the printed process number. The window opens at the next prepared statement. Choose **Step into**, **Step over**, **Step out** or **Continue**. Choose **Detach** or close the window to let the application continue. Attachments do not offer Restart or Stop. The desktop needs embedded source. It uses the executable’s own source map, so a local project directory is unnecessary.

In another terminal, replace `PID` in `cdb attach PID` with the printed number. CDB stops at the next prepared statement. Try `stack`, `locals`, `step over` and `detach`. The program keeps its own input and continues when you disconnect. Use `cdb --record service.cdbt attach PID` to save observations from that point on. A second attachment starts a new history.

Enable this only for a trusted local session. Other processes under your Linux user can request access to the captured data and pause execution while the option is active. CDB checks the peer's user, PID and executable. The program must reach an observation within five seconds. It accepts one debugger at a time. A thread finishes its current work before waiting at its next observation. A thread blocked in system code can stay there. An attached session cannot report the process exit status or recover earlier observations.

## Watch prices and other floating-point values

At a stop with a `float64 price` and an integer `units`, enter `variable add total (price * units)`. If the price is 1.25 and the quantity is 4, `variables` shows `total   float64   5.0`. Use `variable --cond_stop add limit if (price * units >= 5.0)` to stop when the condition becomes true.

The CLI and terminal panels work on captured values. A decimal literal such as `0.25` selects double precision. Use `0.25f32` for single precision. Arithmetic with a double uses double precision. With only single-precision floating operands it rounds each operation to single precision. Values display enough digits to recover the stored number, so `1.1f32` prints as `1.10000002`. Floating division follows IEEE behavior, including infinity and NaN.
