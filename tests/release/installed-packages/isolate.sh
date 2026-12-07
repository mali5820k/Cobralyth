#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# bwrap unshares networking and mounts only system tools, installed artifacts and this fixture directory.
set -euo pipefail
audit=$(realpath "$1"); shift
scripts=$(dirname "$(readlink -f "$0")")
sdk="$audit/installed/clyth-1.0.0"
registries=("$audit"/store/clyth-source-packages-*)
[[ ${#registries[@]} == 1 && -d ${registries[0]} ]] || { echo "Extract one offline source registry in $audit/store" >&2; exit 2; }
registry=${registries[0]}
mkdir -p "$audit"/{tmp,home,projects,companion}
exec bwrap --die-with-parent --unshare-user --unshare-net --uid 0 --gid 0 \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --proc /proc --dev /dev --dir /etc --bind "$audit/tmp" /tmp --bind "$audit/home" /home/tester \
  --ro-bind "$sdk" "/opt/Clyth SDK" --ro-bind "$registry" /store --ro-bind "$scripts" /qualification \
  --bind "$audit/projects" /projects --bind "$audit/companion" /companion --chdir /projects \
  --clearenv --setenv PATH "/opt/Clyth SDK/bin:/usr/bin" --setenv HOME /home/tester --setenv LC_ALL C \
  --setenv TMPDIR /tmp --setenv PYTHONDONTWRITEBYTECODE 1 "$@"
