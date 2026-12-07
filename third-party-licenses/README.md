# Third-party dependency licenses

Clyth uses both source-vendored runtime dependencies and a pinned compiler-support payload. Exact runtime source revisions are recorded in `third-party.lock`; the compiler-owned Zig payload is stored under `compiler-support/zig/<host>/` so a normal Clyth installation does not depend on a system Zig package.

The corresponding upstream license texts and notices are retained either in this directory or inside the redistributed upstream payload itself. The bundled Zig archive retains its own license together with the licenses/notices for bundled libc, libc++, libc++abi, libunwind, and other third-party components. Release packaging must preserve those files.
