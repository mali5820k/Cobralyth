# Offline native toolchain

The x86_64 Linux archive contains the Zig 0.16.0 SDK previously supplied in this
checkout. It was repacked from the existing distribution with sorted entries,
numeric ownership and zero timestamps. Each archived file was compared with
the local SDK before the old source-tree symlink was removed. The adjacent
SHA-256 identifies this repack. Zig and bundled library notices are included.

The resolver applies the existing bounded `strnlen` source repair to a private
copy. A fresh bootstrap can extract the SDK from the archive with an empty
build directory. No stage of Clyth builds Zig.
