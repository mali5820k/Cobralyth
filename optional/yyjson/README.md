# Optional yyjson comparator package

This package is external to the official module payload. `fetch.py` retrieves an
explicit upstream revision into a caller-owned directory and records its exact
commit and MIT notice. It is never fetched by ordinary Clyth builds.

Only the public yyjson C API is used by the comparator. Native std.json remains a
clean-room implementation. No upstream parser/stringifier implementation is
translated or copied into native Clyth. The generated package can be packaged or
installed explicitly with the existing `clyth-pkg` commands.
