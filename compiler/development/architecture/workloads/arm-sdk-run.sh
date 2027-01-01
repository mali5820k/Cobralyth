#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Run the relocatable SDK in a disposable ARM64 Linux guest, without a host share.
set -euo pipefail
if (( $# != 4 )); then
  echo "usage: $0 KERNEL ALPINE_ROOT EXTRACTED_SDK NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi
kernel=$(realpath -e "$1")
root=$(realpath -e "$2")
sdk=$(realpath -e "$3")
out=$(realpath -m "$4")
here=$(dirname "$(realpath "$0")")
[[ $root != / && $out/ != "$root/"* && $out/ != "$sdk/"* ]]
test -f "$kernel"
test -x "$root/bin/busybox"
test -x "$root/usr/lib/llvm20/bin/llvm-as"
test -x "$sdk/bin/clyth"
mkdir "$out"
scratch=$(mktemp -d "$out"/initramfs.XXXXXXXX)
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/opt"
cp -a --reflink=auto "$sdk" "$scratch/opt/clyth-1.1.0"
install -m755 "$here/arm-sdk-guest.sh" "$scratch/init"
# Copy the root and SDK into two aligned newc streams. Do not modify the
# supplied root, run post-install scripts on the host, or expose a network.
export LC_ALL=C
pack() {
  find "$@" -xdev -print0 | sort -z | cpio -0 -o --quiet --owner=0:0 -H newc --renumber-inodes
}
(cd "$root"; find . -xdev \( -path ./init -o -path ./opt \) -prune -o -print0 | sort -z |
  cpio -0 -o --quiet --owner=0:0 -H newc --renumber-inodes) >"$scratch/guest.cpio"
(cd "$scratch"; pack init opt) >>"$scratch/guest.cpio"
sha256sum "$kernel" "$here/arm-sdk-guest.sh" "$sdk/share/clyth/payload.json" >"$out/inputs.sha256"
timeout 3600 "${QEMU_ARM64:-qemu-system-aarch64}" -machine virt,accel=tcg -cpu max -m 6144M -smp 4 \
  -nodefaults -nic none -display none -serial stdio -monitor none -no-reboot -kernel "$kernel" \
  -initrd "$scratch/guest.cpio" -append 'console=ttyAMA0 rdinit=/init panic=-1 quiet' |
  stdbuf -oL tr -d '\r' | tee "$out/console.log"
grep -Fxq 'ARM SDK FINAL PASS' "$out/console.log"
grep -Fxq 'Guest finished with status 0' "$out/console.log"
