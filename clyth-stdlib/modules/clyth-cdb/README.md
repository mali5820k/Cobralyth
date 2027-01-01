# clyth-cdb

Track a private field with `variable add balance order.balance`. At a live stop, `variables` resolves the path again against the reporting thread. A value marked `live` comes from the paused program. Stepping backward or replaying a recording shows only recorded observations. Conditions and arithmetic expressions still require recorded operands.

## CDB live inspection and desktop attachment

Build the application with `clyth build --debug main.clyth -o app` and start it with `CLYTH_CDB_ATTACH=1 ./app`. Use `cdb-desktop attach PID` from the SDK or `cdb attach PID` from the standalone debugger under the same Linux account. Detaching leaves the application running. Live inspection includes private fields, owned children, strings and collection elements beyond the recording preview. Use `inspect order` or `inspect items[70].price` at the CLI. The compiler supplies layouts for supported types. A recording, another thread’s most recent observation and an optimized release executable cannot recover uncaptured values. The desktop shows up to 8,192 expanded fields at a live stop.


At a live breakpoint, use `inspect box` before and after assigning a new `Box<int32>` to the same variable. CDB checks concrete field layouts against the compiled program. It reads the current object at each stop. An expired alias is unavailable. Rebuild older debug applications to add this metadata.

Semantic recording, inspection, replay and branching. The engine, command line, graphical viewer and fingerprint utility share a release. The installed SDK adds native Clyth stops and optimized symbol lookup. GDB is optional for foreign frames.

The engine has no package dependencies. The CLI uses clyth-cli. For a separate tool build, run `bash build-tool.sh cli`, `bash build-tool.sh gui` or `bash build-tool.sh fingerprint`. Output goes to `.build/TOOL/cdb-TOOL`. The GUI tool alone needs clyth-gui and the fingerprint utility alone needs clyth-tls. The build script uses sibling source directories in this checkout. Use the SDK distribution for the window renderer and its platform support.

## CDB invoice workshop

## Debug a program with just two files

Build on the SDK machine. Copy the resulting `quote` and the SDK's `bin/cdb` to a Linux x86-64 machine. You can leave the source tree and the SDK behind. Keep the debug program and its recordings private because they normally contain source and runtime values.

```sh
SDK=$(dirname "$(dirname "$(command -v clyth)")")
cp "$SDK/share/clyth/examples/cdb-workshop/native.clyth" .
clyth build --debug native.clyth -o quote
cdb --record invoice.cdbt run ./quote
```

At the prompt, type the following commands. The program waits until you type `start`.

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

The first stop comes just before the return on line 6. Both subtotal and price read 825. The second stop comes on line 13 when the shipping charge brings the amount due to 950. Remove the condition before resuming because `main` also sets `due` to 950 when it joins the worker. The program exits with status 0. An unavailable value means the current statement has no captured value for that name.

### Switch threads

At the first stop, `threads` marks the selected thread with an arrow. The worker is paused inside `lineTotal`. Switch to `main` to check the caller's `units` value of 3. Its last line may be the launch or the join, depending on scheduling. Use `thread switch current` to return to the worker or `thread switch 2` to select it by its CDB number.

- `show`, `stack`, `locals` and `variables` follow your selection. Switching leaves execution and the recording cursor in place.
- When CDB launches the program it waits for Linux to stop all threads in the program before presenting the prompt. The reporting thread supplies the current values. **Last observed** means the values captured at that thread's most recent statement. These are CDB thread numbers, assigned as threads report. Only threads with observations in the instrumented program are visible.
- After selecting a thread, `step` waits for its next prepared statement. Other threads can still hit breakpoints and conditions. `resume` continues the program. Use `live` before resuming from history.
- In the standalone terminal panels, press **3**, select a thread with the arrows and press **Enter**. Press **1** for locals, **2** for the stack and **End** to return to the latest stop. At a live stop, **s** steps the selected thread.

### Find source and commands

At the prompt, press Tab after `breakpoint add ` to see file and function names. Press Tab after the filename and colon to see executable lines. The up and down arrows recall earlier commands. Use `show FILE`, `show FILE:LINE`, `show FUNCTION` or `search TEXT` to explore the embedded entry source. Function listings span prepared statements.

| Task | Command |
|---|---|
| Add a breakpoint | `breakpoint add [name] FILE:LINE` or `breakpoint add [name] FUNCTION` |
| Stop only on matching visits | `breakpoint add invoice native.clyth:6 if (subtotal > 0)` |
| Review or remove | `breakpoints`, `breakpoint rm invoice`, `breakpoint remove 1` or `breakpoint rm native.clyth:6` |
| Inspect once | `show subtotal`, `locals`, `stack` or `threads` |
| Track an expression | `variable add price (units * unitPrice)` or `variable add (units * unitPrice)` |
| Review or remove | `variables`, `variable rm price` or `variable rm (units * unitPrice)` |
| Stop when a condition becomes true | `variable --cond_stop add [name] if (due == 950)` |
| Control execution | `start`, `step`, `step into`, `step over`, `step out`, `resume`, `stop` or `exit` |

A name precedes the target. If the whole argument parses as an expression, CDB tracks it under its own text. Breakpoint numbers stay fixed after removal. Duplicate names are rejected. The expression reader supports captured integer, floating-point and boolean locals, parentheses, arithmetic, comparisons and boolean operations. Checked integer arithmetic covers signed and unsigned 64-bit operands. Integer division by zero or an out-of-range integer result is reported without running any program code. Calls and assignments are rejected. A conditional variable stops on the first observed true result in each invocation and rearms after a false result. A conditional breakpoint tests every visit to its line.

### Recording and playback

Omit `--record FILE` for an ordinary run. The path must be new. All arguments after the executable go to the program. Press Ctrl+C while running to request a pause at the next prepared statement. Workers run concurrently until a stop is selected. A thread blocked between prepared statements cannot report a new location. The program receives end of file on standard input.

```sh
cdb verify invoice.cdbt
cdb timeline invoice.cdbt
cdb replay invoice.cdbt
```

In playback, type `start`, then `step forward` or `resume`. Use `timeline`, `goto 3` and `step backward` to inspect observed values. Use `live` to get back to the latest observation before resuming. Older observations cannot restore program memory or undo external operations. The standalone CDBR2 recording includes the embedded source map. The original semantic CDBT v1 recordings still use `cdb tui FILE` and the semantic commands below.

Use `cdb --tui run ./quote` for the terminal panels. Enter breakpoints at the prompt, type `start`, then use s to step, n to step over, o to step out, c to resume and q to leave. Use `cdb --tui replay invoice.cdbt` for playback.

### Debug a project with several files

Run `clyth build --debug . -o app` in a project with a `sources.txt` file. Start `cdb run ./app` and type `files` to see the embedded files. If line 5 of `main.clyth` calls a function in `tax.clyth`, set `breakpoint add check main.clyth:5` and type `start`. Use `step into` to follow the call. Each file starts at line 1. The same names work in a recording.

For a local declared with `Bill item = new Bill();` where Bill contains just two public int32 fields, try `show item`, `show item.price` and `variable add amount (item.units * item.price)`. CDB reads the fields captured before the statement, without calling a getter. The builder can stop offering a field once the object itself is passed elsewhere. Use `locals` at the stop to check availability.

### Step into an imported module

Build the application with `clyth build --debug cart.clyth --module prices=prices.cmod --debug-module prices=prices.clyth -o cart`. For a bundled library, use `--debug-module clyth-math`. Repeat the flag for each import to explore. CDB checks that the source reproduces the compiled module before adding stops. Give each source file a distinct basename. At the calling line, use `step into` to enter the module and `step out` to return.

In the desktop workbench, open **Tracked** and type a name or calculation in **Variable or expression** and press Enter. In the invoice recording at step 13, try `total + quantity`. The answer is 34. Expressions use observations for the selected frame and stop. Missing operands are unavailable. Calls and assignments are rejected. **Rerun with a different input** asks the recorder to create a separate trace with one input changed. It leaves the original file intact.

**Locals** shows the values CDB discovers in the selected frame. **Tracked** puts your expressions above **Other locals**. Collapse the ownership diagram or native call stack to give the inspector more space. Click **Track** next to a local or type an expression. Use **Remove** in **Tracked** or **Untrack** in **Locals** to stop following a value. This leaves the variable in the program and keeps the remaining rows in order. Drag the slider to review past stops. **Play** advances through prepared stops. **Pause** takes effect at a stop. **Restart** starts a fresh live process or rewinds a recording. Replaying a recording cannot repeat external writes.

### Inspect a child record or a vector

In a debug build, try `show order.customer.id` after assigning a new child to a local record. Use `show order` to expand the visible scalar fields, including nested records. CDB also follows simple aliases and borrowed record parameters. Each path must pass compiler checks. After an ownership change or an unproved call a path can disappear.

For a local `Vector<int32> scores = [20];`, use `show scores`, `show scores.size` or `show scores[0]`. CDB records the current length and up to 64 elements per vector, subject to the space left after scalar values. A stop before an append shows the old length. Step over it to see the new length. An empty vector has no element entries. A live worker loan hides the vector until the join. Replay reads the values captured at the stop.

Use `inspect order` at a live stop to expand the current object. A path can include a private field, an owned child or a collection index. For example, `inspect order.items[70].price` reads a price even if it falls outside the recorded preview. Use `inspect this` inside a method. The command follows initialized values and never invokes a getter. In a numeric map, `table[0].key` and `table[0].value` describe the first occupied entry in storage order. The index is a display position and can change after insertion or removal.

The compiler emits type descriptions and per-statement roots in debug builds. LLVM determines each field offset. The target formats the reporting thread’s current values when you pause. The live expansion has a 16 MiB transport budget, a 2,047-byte path limit and a nesting limit of 128. Unsupported layouts appear as opaque. The current collection support covers dense vectors, vectors of ordinary records, and plain numeric lists, maps and sets. Unknown foreign layouts, objects without a live root and arbitrary addresses are unavailable. A debug build can expose private fields and source text. Only share it with people authorized to see that data.

Recordings keep the compact 512-word preview. Use `show` when viewing history. To record a specific later index, build with `--line 45 --watch '45:scores[249]'` and substitute the statement where your vector is live. A build with explicit watches captures only the requested selection. When inserting a stop would change an optimized loop, the automatic builder can omit the loop stops and report their line numbers. It still requires equivalent LLVM for the application.

### Attach to a running debug program

Build your program with the matching SDK. In the terminal where the program will run, use the following commands for a long-running application.

```sh
clyth build --debug main.clyth -o app
CLYTH_CDB_ATTACH=1 ./app &
echo $!
```

To attach from the SDK desktop, run `cdb-desktop attach PID` with the printed process number. The window opens at the next prepared statement. Choose **Step into**, **Step over**, **Step out** or **Continue**. Choose **Detach** or close the window to let the application continue. Attachments do not offer Restart or Stop. The desktop needs embedded source. It uses the executable’s own source map, so a local project directory is unnecessary.

In another terminal, replace `PID` in `cdb attach PID` with the printed number. CDB stops at the next prepared statement. Try `stack`, `locals`, `step over` and `detach`. The program keeps its own input and continues when you disconnect. Use `cdb --record service.cdbt attach PID` to save observations from that point on. A second attachment starts a new history.

Enable this only for a trusted local session. Other processes under your Linux user can request access to the captured data and pause execution while the option is active. CDB checks the peer's user, PID and executable. The program must reach an observation within five seconds. It accepts one debugger at a time. A thread finishes its current work before waiting at its next observation. A thread blocked in system code can stay there. An attached session cannot report the process exit status or recover earlier observations.

### Watch prices and other floating-point values

At a stop with a `float64 price` and an integer `units`, enter `variable add total (price * units)`. If the price is 1.25 and the quantity is 4, `variables` shows `total   float64   5.0`. Use `variable --cond_stop add limit if (price * units >= 5.0)` to stop when the condition becomes true.

The CLI and terminal panels work on captured values. A decimal literal such as `0.25` selects double precision. Use `0.25f32` for single precision. Arithmetic with a double uses double precision. With only single-precision floating operands it rounds each operation to single precision. Values display enough digits to recover the stored number, so `1.1f32` prints as `1.10000002`. Floating division follows IEEE behavior, including infinity and NaN.

### Build scope

`clyth build --debug` reads the project entry or a project-local `sources.txt` and defaults to `app`. The builder prepares complete single-line statements in top-level functions, routines and simple struct methods, with up to 512 initialized scalar locals and parameters at a time. It checks the transformed LLVM against the ordinary program before linking. Use `--line N` and `--watch N:NAME` for explicit selection. Use `--no-source` to omit the listing. Debug locations can still reveal paths. Use separate output names for ordinary and debug builds.

The build host needs the SDK, Python 3, LLVM utilities and readelf. A multi-file build instruments files in manifest order. Use distinct source basenames. Imports have internal stops when selected with `--debug-module`. Use `locals`, `show name` or `variable add name` to inspect bool, float32, float64 and signed or unsigned 8-, 16-, 32- and 64-bit integers with a local slot. Checked compound expressions reject overflow. CDB can also inspect initialized scalar fields of local records and their visible children. The standalone CLI and TUI require Linux with procfs and local socket pairs. The desktop still uses its SDK presenter and companion files.

## Explore the semantic invoice

Run `cdb-desktop --demo invoice-session` with the v1.1.0 SDK on PATH. The directory must be new. CDB builds the recorder, records four items and opens step 13 with the source and a stop at line 66. Select **Replay** to check the same input. Select **Branch input**, change 4 to 5 and confirm. The new recording goes to `five.cdbt`. No trace is overwritten.

For the terminal alone, start in another empty directory.

```sh
SDK=$(dirname "$(dirname "$(command -v clyth)")")
cp "$SDK/share/clyth/examples/cdb-workshop/invoice.clyth" .
clyth build invoice.clyth -o invoice
./invoice ordinary.cdbt 4
cdb explore ordinary.cdbt --at 13
```

The selected event reads `total = 30`. Type `n` and Enter to see destruction, `p` to go back and `q` to quit. Use `--once` to print a page to a pipe. Replay runs a recorder again. Branching verifies the original prefix before switching recordings.

Run `python3 "$SDK/share/clyth/examples/cdb-workshop/session.py" --sdk "$SDK" --out semantic` for a complete CLI session. To test CDB source stops, run `python3 "$SDK/share/clyth/examples/cdb-workshop/native-session.py" --bin "$SDK/bin" --source-dir "$SDK/share/clyth/examples/cdb-workshop" --out native`. A native snapshot records observations. Moving through it does not move a live process backwards.

## Inspect a recording in the terminal

Use `cdb tui ordinary.cdbt --at 13` on a Linux terminal. Move with the arrows, Home, End, Page Up or Page Down. Press Tab to focus the inspector, 1 to 4 to select a panel and Enter to jump from an observation to its event. Type `:13` and Enter to go directly to step 13. Click an event or scrub the progress bar. Press `q` to exit. Below 88 columns the focused panel fills the screen. Use `cdb explore ordinary.cdbt --at 13 --once` for pipes.

## Stop a native Clyth program without GDB

```sh
cp "$SDK/share/clyth/examples/cdb-workshop/native.clyth" .
cdb-build-debug native.clyth --line 11 --line 6 --line 13 --watch 6:subtotal --watch 13:due -o quote
cdb-debug ./quote
```

At line 11 type `step`, `locals`, `stack`, `continue`, `locals` and `continue`. Inside lineTotal the subtotal is 825 cents. In quote the amount due is 950. Use `break LINE`, `delete LINE` and `stops` for sites selected at build time. `next` and `out` follow the same worker's observed call depth. An enabled breakpoint may stop first. Only instrumented frames appear. A stop suspends the reporting worker. Other workers can run to their next observation. Watches show raw unsigned integer words. The debuggee receives EOF on stdin. This workflow requires a local Linux socket pair, the SDK debug builder and Python 3. GDB remains accessible for foreign code with `cdb-debug --gdb PROGRAM`.

```sh
cdb-record -o quote.cdbt ./quote
cdb tui quote.cdbt
```

## Control a running Clyth program

Use the executable you built above. Each command launches a new run. Choose the desktop or terminal.

```sh
cdb-debug --gui --line 11 ./quote
cdb-debug --tui --line 11 ./quote
```

Both start on the worker at line 11. **Step into** reaches line 6. The inspector shows `subtotal = 825 (0x339)`. **Step out** reaches line 13 with `due = 950 (0x3b6)`. **Continue** lets the program finish. In the terminal use **s** for step, **n** for over, **o** for out, **c** to continue and **q** to end the session.

Build-time `--line` selects the possible stops. Launch-time `--line` enables only the listed breakpoints. Omitting it enables all prepared sites, so an enabled breakpoint can interrupt Step over or Step out. On the desktop click a prepared source line number to toggle it. Other lines require rebuilding. Selecting an earlier event leaves the process paused. Choose **Back to live stop** or press End in the terminal before resuming execution.

These views show recorded observations up to the current stop. The desktop preserves the theme, tracked names and breakpoints across stops. Each view has a maximum of 1,024 observed stops by default. Run a terminal CLI session for ordinary program output. Live frontends reserve their display streams and discard the program's standard output.

## Look up an optimized code address

```sh
cdb-build-debug native.clyth --symbols --watch 19:units --watch 21:due -o quote-opt
cdb-debug --lines quote-opt
```

Copy a hexadecimal address from the line 21 row and run `cdb-debug --resolve quote-opt ADDRESS`. The workshop build identifies the register holding `due` there. A register name is a location, not its current contents. The instruction on line 19 has a known constant for `units`. Results depend on the optimized build.

Without explicit lines, CDB tries complete, single-line statements in ordinary top-level functions. Use repeated `--line` options to narrow the selection. A location can disappear or have several addresses after optimization. Watches describe existing integer storage only. They never force an extra load in this mode. Keep `quote-opt.debug` and `quote-opt.cdb.json` with the unchanged optimized executable. The builder rejects inconsistent layouts or an empty mapping. Symbol files may contain private paths.

## Install and test

Run from this module directory with the Linux x86-64 v1.1.0 SDK on your PATH. The compiler resolves imports offline.

```sh
clythc build tests/check.clyth -o check
./check
```

Use `import clyth-cdb` in application source. The engine has no external package imports. The source archive is named `clyth-cdb.tar.gz`. For manual builds use the same module names with `build-module --name` and `--module`. The standard library is a compiler target.

## Check a local development archive

```sh
python3 -B build-release.py --cli "$(command -v clythp)" --out .build/local
(cd .build/local && sha256sum --strict -c SHA256SUMS)
```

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
