# Debug an invoice with the installed Clyth SDK

This workshop exercises both ways to use CDB. Start with the recorded invoice to see the same object move through a queue. Then stop a running native program and inspect its worker thread in GDB. Use the revision 4 x86-64 Linux SDK for this walkthrough.

The preserved revision 3 demonstration archive includes both source programs, their transcripts, original trace files, qualification receipts and 13 actual screenshots. Open `RESULTS.md` inside the archive for the observed outcomes. When using the archive independently, run the commands below from its extracted directory instead of changing to `examples/cdb-workshop`.

## Install and build

From the compiler repository root, extract the portable SDK. Keep the SDK directory together when relocating it. If you already installed the same SDK, set `SDK` to its root and add its `bin` directory to your path.

```sh
mkdir -p "$HOME/clyth-workshop"
tar -xzf dist/artifacts/1.0.0-4/clyth-1.0.0-4-linux-x86_64.tar.gz -C "$HOME/clyth-workshop"
export SDK="$HOME/clyth-workshop/clyth-1.0.0"
export PATH="$SDK/bin:$PATH"
cd examples/cdb-workshop
```

To run the complete recorded investigation, including every command listed by `cdb --help`, use an empty output directory. The script writes genuine command output to `cli-session.txt` and exit statuses and hashes to `receipt.json`. Python 3 drives the transcript. The application and trace reader are native Clyth executables.

```sh
python3 session.py --sdk "$SDK" --out "$HOME/clyth-workshop/session"
cd "$HOME/clyth-workshop/session"
```

For a manual session in a fresh directory containing `invoice.clyth`, these are the essential commands.

```sh
clythc build invoice.clyth --module "cdb=$SDK/share/clyth/modules/cdb.cmod" -o invoice
./invoice ordinary.cdbt 4
cdb timeline ordinary.cdbt
cdb break ordinary.cdbt invoice.clyth 66
cdb back ordinary.cdbt 13
cdb next ordinary.cdbt 12
cdb threads ordinary.cdbt 7
cdb stack ordinary.cdbt 10 1
cdb get ordinary.cdbt 13 1 total
cdb lifetime ordinary.cdbt 14 1
cdb get ordinary.cdbt 14 1 preview
```

Four items cost 28, plus 2 shipping. Object 1 begins as `draft`, is borrowed as `preview`, moves into `pending[0]`, transfers back out as `paid`, and is destroyed. Lifetime inspection at step 14 still displays the origin of the borrow and when its backing disappeared. The program never dereferences the destroyed object. Steps 5–8 report values returned by the joined Clythroutine. Their order expresses the application's deterministic merge of observations. Native thread scheduling is visible in the separate GDB session.

## Replay or change the quantity

Use fresh output filenames. The shell wrapper checks the input identity and original prefix before publishing a branch to a new path.

```sh
./invoice replay.cdbt '' ordinary.cdbt
cdb diff ordinary.cdbt replay.cdbt
cdb-branch "$SDK/bin/cdb" ./invoice ordinary.cdbt 3 5 five.cdbt
cdb verify-tape ordinary.cdbt 3 5 five.cdbt
cdb diff ordinary.cdbt five.cdbt
cdb get five.cdbt 13 1 total
```

The replay reads the original recorded quantity. The branch runs the program again with quantity 5 and produces 37. A comparison that finds the expected difference exits with status 3. `back`, `rbreak` and `line-back` search recorded history. The CLI takes an explicit step with each command. Save a cursor with `cdb session ordinary.cdbt 13 invoice.clyth 66 cursor.cdbs`; restore it with `cdb resume ordinary.cdbt cursor.cdbs`.

## Launch the graphical inspector

The SDK supplies the graphical workbench, fonts and private rendering libraries. From the workshop’s session directory, open the recording on an accessible X11 or XWayland display.

```sh
cdb-desktop --check
cdb-desktop ordinary.cdbt invoice.clyth 66 --source invoice.clyth \
  --recorder ./invoice --output five-from-gui.cdbt
```

Run to the recorded breakpoint. Inspect the syntax-highlighted statement and Locals, click an event in the timeline, then inspect the ownership graph, history, stack or threads. Replay verifies the recording against a fresh execution. In the branch dialog, select the recorded quantity and change it to 5. CDB validates the new recording before opening it. The output path must be unused. Supplying a recorder is optional for browsing. The original trace remains available after branching.

## Stop a running native process

From the workshop source directory, with the SDK on your path, build a debug companion and start the installed native debugger. The companion builder needs Python 3 and compatible LLVM command-line tools. The host needs GDB or gdb.minimal and permission to trace its own child. The companion's source map is needed by the recorder.

```sh
cdb-build-debug native.clyth -o quote-debug \
  --line 6 --watch 6:units --watch 6:unitPrice --watch 6:subtotal \
  --line 11 --watch 11:units --watch 11:unitPrice --watch 11:shipping \
  --line 13 --watch 13:subtotal --watch 13:shipping --watch 13:due \
  --line 19 --watch 19:units --watch 19:unitPrice --line 21 --watch 21:due
cdb-debug ./quote-debug
```

For an unattended repeat of the native session and capture, run `python3 native-session.py --bin "$SDK/bin" --source-dir . --out "$HOME/clyth-workshop/native"` from the workshop source directory.

At the GDB prompt, enter `source native.gdb` for the complete reproducible session. It stops inside the worker, steps into a function, inspects locals and a backtrace, and returns to the main thread after the join. To record the selected native stops separately, run these commands from the same directory.

```sh
cdb-record --cdb "$SDK/bin/cdb" -o quote.cdbt ./quote-debug
cdb verify quote.cdbt
cdb timeline quote.cdbt
```

A native capture includes the values and source locations available at the chosen stops. Application-defined ownership IDs, semantic replay inputs and execution branches come from the instrumented invoice. There is no reverse native process execution in this release.
