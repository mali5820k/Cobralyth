#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Run from the package root after synchronizing the release lock.
set -eu
out=${1:?Pass an empty output directory}
mkdir "$out"
for example in configmap list-pods list-pods-client-cert resources; do
    clythc build "examples/kubeclient/$example.clyth" -o "$out/$example"
done
unshare --user --map-root-user --net sh -ec '
    ip link set lo up
    exec python3 -B tests/local-kube-api.py --client "$1/list-pods" \
        --certificate-client "$1/list-pods-client-cert" --request-client-certificate \
        --client-intermediate --apiserver "$2" --etcd "$3" --out "$1/receipt"
' test "$out" "${KUBE_APISERVER:?Set KUBE_APISERVER}" "${ETCD:?Set ETCD}"
