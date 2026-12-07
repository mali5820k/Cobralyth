# Clyth De-Bugger desktop workbench

The native Clyth workbench uses the GUI package's themed components. Open a CDBT trace with the desktop launcher. Source text comes from files you explicitly supply. Click a line number to set or clear a recorded breakpoint. Use the timeline dots, source toolbar, graph nodes and inspector rows to navigate observations. The Stack and Threads tabs let you inspect a different frame while keeping the timeline cursor fixed.
- `native-debug.sh PROGRAM [ARG ...]` opens the caller's local GDB with the selected executable. Native registers, threads, machine addresses and instructions belong to that external backend. It requires the host to permit tracing its own child. The qualified SDK emits optimized, stripped executables without Clyth DWARF. Semantic source witnesses, logical object identities, selected memory bytes and worker IDs are provided by the instrumented program.
- `cdb verify TRACE` validates imported CDBT structure and lifecycle. `cdb export TRACE DEST` encodes the validated events into the destination. Supply a distinct disposable destination for direct exports. `cdb session` records one cursor and source breakpoint bound to a content fingerprint. `cdb resume` requires the matching trace. Keep both files to transport an inspection session.

## Desktop workbench

With the SDK and its desktop launcher on your path, open an instrumented recording and a local source file:

```sh
cdb-desktop original.cdbt invoice.clyth 66 --source ./invoice.clyth
cdb-desktop original.cdbt invoice.clyth 66 --source ./invoice.clyth \
    --recorder ./invoice --output ./quantity-five.cdbt
```

The gutter marks a recorded breakpoint and the current observation. The source viewer scrolls independently of the timeline. Tabs and source files are keyboard-accessible. Theme switches between midnight and light palettes. The ownership diagram links the object's recorded first owner and most recently observed view to its current or destroyed owner. Click a node to inspect its observation; History lists all recorded transitions. Size and position are recomputed when the window resizes.

Open **Session → Replay original input** to verify an exact re-execution. To change a value, choose **Branch with new input**, select an input observation, edit its replacement and choose **Create branch**. Only an explicitly selected recorder is executable. It must implement the recorded application calling convention described above. The installed POSIX companion uses separate arguments, private staging beside the chosen output, and the adjacent native CDB verifier. It compares every event on an exact replay and verifies the original prefix plus the input tape before publishing a branch. An existing output file is preserved. A recorder or verifier invocation is limited to 60 seconds; a failed run leaves the original trace intact.

For a multi-file capture, repeat `--source FILE` for distinct recorded basenames. Use `--source-map RECORDED_PATH LOCAL_FILE` for absolute paths, changed checkout roots or basename collisions. The viewer uses only those local files. CDBT v1 contains source coordinates, so the developer must select the corresponding source revision.

To inspect saved GDB stops, add `--native-capture`. The native capture exposes recorded threads, frames and watched values. Live native control belongs to `cdb-debug EXECUTABLE`; recorded navigation cannot reverse the running process. CDBT v1 has no automatic provenance marker that distinguishes an instrumented program from a GDB recording.
