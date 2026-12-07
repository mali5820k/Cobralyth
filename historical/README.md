# Historical compiler sources and recovery

The sealed bootstrap excludes this tree. The pre-clean archives, checksums, recovery instructions and original validation evidence remain together in [pre-clean](pre-clean/RESTORE.md). The original Python ownership model and dated architectural notes are historical inputs.

Earlier optimization, exception, ownership and runtime experiments live under `campaigns/`. Their scripts describe the repository layout at the time of measurement. To reproduce one in its original topology, restore its matching source snapshot into a separate checkout and materialize the named campaign directory at the root there. Active build and release commands are in the root README.

`experimental-mecc-og/` preserves the former optional ownership experiment.
Its original instructions describe an archived compiler. The supported release
build and SDK never select that ownership runtime. `legacy-workflows/` holds
the retired registry script for source reference.
