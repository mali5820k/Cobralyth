# Reproduce the CDB desktop workshop

The test drives the installed desktop on an isolated 1440 × 960 X11 display and captures its window pixels. On a Linux x86-64 host, prepare the SDK and supply Xvfb, xdotool, xwd, ImageMagick 7, Python 3, GNU coreutils, GDB and the LLVM prerequisites documented in the workshop. The graphical debugger itself uses the SDK's private rendering libraries. X11 creates its normal display socket for the duration of the test.

From the compiler repository, set `SDK` to the directory containing the installed `bin` and `share` directories. Use three new output directories for each run.

```sh
WORK="$PWD/.build/cdb-window-workshop"
SRC="$SDK/share/clyth/examples/cdb-workshop"
mkdir -p "$WORK"
python3 "$SRC/session.py" --sdk "$SDK" --out "$WORK/recorded"
python3 "$SRC/native-session.py" --bin "$SDK/bin" --source-dir "$SRC" --out "$WORK/native"
./ecosystem/cdb/tests/capture-workshop.sh "$SDK" "$WORK/recorded" "$WORK/native" "$WORK/windows"
```

The semantic session loads `recorded/ordinary.cdbt`, displays `recorded/invoice.clyth`, and re-executes the explicitly supplied `recorded/invoice`. Its quantity changes from 4 to 5, and the observed total from 30 to 37. A CLI verification independently checks the resulting `windows/branch.cdbt`. The native session opens `native/quote.cdbt` recorded from GDB, resolves its saved source key through the recorded debug manifest, and loads the installed `native.clyth`. Live native stepping happens in `cdb-debug`.

The resulting PNGs show the original source and breakpoint, ownership destruction and history, stack, threads, replay dialog and result, branch editor and result, light theme, a resized window, and a native source capture. XWD files preserve the original window pixels. The checksum list covers both formats and the new branch.
