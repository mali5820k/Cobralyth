# Experimental MECC OG

Build this compiler using the existing verified recovery/bootstrap path with production ownership selected (leave CLYTH_OWNERSHIP_MODE unset). Zig0.16.0, Core ON, LLVM O2, LTO OFF, MECC ON and -j4 remain pinned.

Opt in only when compiling an experimental target:

    CLYTH_OWNERSHIP_MODE=og clyth build program.clyth --mecc=true -j4 -o program

The distribution root must include og/runtime. Do not combine OG with the older static-ownership debug experiment or --mecc=false. Statically solved paths emit ordinary allocation/move/borrow/cleanup. Unresolved paths use independent OG dynamic guards. Debug/accounting options are documented in runtime/README.md and scripts. CLYTH_OG_ACCOUNTING=1 adds diagnostic native-event counters; it is excluded from timed binaries.

This is a source-development checkpoint, not a production ownership replacement. Read FINAL_REPORT.md and STATUS.md before use. No H2-specific compiler rules were added. General growing-container, retained backing, deferred-generation and cross-region borrow closure remain incomplete in source extraction/static transport.
