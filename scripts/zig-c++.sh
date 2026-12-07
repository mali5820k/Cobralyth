#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -Eeuo pipefail

# Canonical C++ compiler/linker wrapper for Clyth implementation dependencies.
# The pinned Zig payload supplies its matching LLVM libc++/ABI/unwind sources
# and the target musl libc. C++ remains behind explicit native/C ABI boundaries.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${CLYTH_ZIG_TARGET:=x86_64-linux-musl}"
: "${CLYTH_ZIG_STATIC:=1}"
: "${CLYTH_ZIG_CXX_STDLIB:=libc++}"

if [[ -x "$SCRIPT_DIR/resolve-zig.sh" ]]; then
  CLYTH_ZIG="$("$SCRIPT_DIR/resolve-zig.sh")"
else
  printf 'error: resolve-zig.sh is missing beside zig-c++.sh\n' >&2
  exit 2
fi
export CLYTH_ZIG

args=("$@")
has_target=0
has_stdlib=0
link_mode=1
for arg in "${args[@]}"; do
  case "$arg" in
    -target|--target|--target=*) has_target=1 ;;
    -stdlib=*|--stdlib=*) has_stdlib=1 ;;
    -c|-S|-E|-M|-MM) link_mode=0 ;;
  esac
done

cmd=("$CLYTH_ZIG" c++ -fno-sanitize=all)
if [[ "$has_target" -eq 0 ]]; then
  cmd+=(-target "$CLYTH_ZIG_TARGET")
fi
if [[ "$has_stdlib" -eq 0 ]]; then
  cmd+=(-stdlib="$CLYTH_ZIG_CXX_STDLIB")
fi
if [[ "$CLYTH_ZIG_STATIC" == "1" && "$link_mode" -eq 1 ]]; then
  cmd+=(-static)
fi
cmd+=("${args[@]}")
# Production-policy comparison: all generated and native inputs use O2.
cmd+=(-O2)
if [[ "${CLYTH_PRODUCTION_LTO:-off}" == "thin" ]]; then cmd+=(-flto=thin); fi
if [[ "${CLYTH_PRODUCTION_LTO:-off}" == "full" ]]; then cmd+=(-flto=full); fi
if [[ -n "${CLYTH_POLICY_COMMAND_LOG:-}" ]]; then
  printf '%q ' "${cmd[@]}" >> "$CLYTH_POLICY_COMMAND_LOG"
  printf '\n' >> "$CLYTH_POLICY_COMMAND_LOG"
fi
if [[ "$link_mode" == "1" && -n "${CLYTH_POLICY_COMMAND_LOG:-}" ]]; then
  started="$EPOCHREALTIME"
  "${cmd[@]}"
  printf '%s %s\n' "$started" "$EPOCHREALTIME" >> "${CLYTH_POLICY_COMMAND_LOG}.links"
else
  exec "${cmd[@]}"
fi
