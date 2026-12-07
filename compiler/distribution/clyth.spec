# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
Name: clyth
Version: @VERSION@
Release: @REVISION@
Summary: Clyth native compiler, standard library, and language server
License: MIT AND Unlicense AND BSD-3-Clause AND Apache-2.0 AND BSL-1.0 AND Unicode-DFS-2016 AND (Apache-2.0 WITH LLVM-exception) AND Zlib AND BSD-2-Clause AND LicenseRef-musl-distribution AND OFL-1.1 AND (GPL-3.0-or-later WITH GCC-exception-3.1) AND SGI-B-2.0 AND X11 AND HPND AND ISC
URL: https://github.com/mali5820k/Cobralyth
ExclusiveArch: x86_64
AutoReqProv: no
Requires: bash, python3 >= 3.11, coreutils, findutils, grep, file, binutils
Recommends: ca-certificates
%global debug_package %{nil}
# Preserve stripped, qualified native objects and toolchain byte for byte.
%global __os_install_post %{nil}
%description
Self-hosted Clyth compiler with pinned x86-64 Linux musl toolchain,
native standard library, local modules and editor-independent language server.
%install
mkdir -p "%{buildroot}"
cp -a "$CLYTH_RELEASE_PAYLOAD/." "%{buildroot}/"
%files
%defattr(-,root,root,-)
@COMMANDS@
/usr/lib/clyth
/usr/share/clyth
%doc /usr/share/doc/clyth
%license /usr/share/licenses/clyth
