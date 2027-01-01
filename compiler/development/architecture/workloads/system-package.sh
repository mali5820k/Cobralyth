#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Run inside a disposable container. Mount old/new archives and cached distro prerequisites.
set -euo pipefail
test -e /run/.containerenv || test -e /.dockerenv
test ! -e /usr/bin/clythc
mkdir -p '/work/with spaces'
cd '/work/with spaces'
printf '%s\n' 'int32 main(){emitText("hello from Clyth\n");return 0;}' > greeting.clyth
check_hello() {
    clythc build greeting.clyth -o greeting
    test "$(./greeting)" = 'hello from Clyth'
    clythp --version
    clythc --version
}
case "$1" in
  debian)
    export DEBIAN_FRONTEND=noninteractive
    apt-get install -y --no-install-recommends /packages/*.deb /old/clyth_1.0.0_amd64.deb
    check_hello
    apt-get install -y --no-install-recommends /new/clyth_1.0.0-2_amd64.deb
    test "$(dpkg-query -W -f='${Version}' clyth)" = 1.0.0-2
    ;;
  fedora)
    shopt -s nullglob
    dnf install -y --disablerepo='*' /packages/*.x86_64.rpm /packages/*.noarch.rpm /old/clyth-1.0.0.x86_64.rpm
    check_hello
    dnf upgrade -y --disablerepo='*' /new/clyth-1.0.0-2.x86_64.rpm
    test "$(rpm -q --qf '%{VERSION}-%{RELEASE}' clyth)" = 1.0.0-2
    ;;
  *) exit 2 ;;
esac
check_hello
clythc new ordinary
clythc build ordinary -o generated
./generated
python3 -B /qualify/demo/installed.py /usr/bin/clythc "$PWD/packet"
if [[ $1 == debian ]]; then apt-get purge -y clyth; else dnf remove -y --disablerepo='*' clyth; fi
for path in /usr/{bin/clythc,bin/clythp,bin/cdb,bin/clyth-lsp,lib/clyth}; do test ! -e "$path" && test ! -L "$path"; done
test "$(./greeting)" = 'hello from Clyth'
echo "PASS $1 install upgrade native compilation and removal"
