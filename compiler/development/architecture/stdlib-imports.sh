# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Run after normalizing all sources, including editor overlays. SDK modules
# precede any external bindings that use them. Preserve explicit --module.
resolve_stdlib() {
    local lib="$prefix/../../../../share/clyth/stdlib"
    local binding name obj dep deps digest requirements needed input="$source"
    local -A explicit=()
    local -a selected=()
    if (( ${#bindings[@]} )); then
        input="$work/with-module-imports"
        cat "$source" > "$input"
        printf '\n' >> "$input"
        for binding in "${bindings[@]}"; do
            name="${binding%%=*}"; obj="${binding#*=}"
            [[ "$name" =~ ^[A-Za-z_][A-Za-z_0-9]*(-[A-Za-z_0-9]+)*$ && -f "$obj" ]] || usage
            explicit[$name]=1
            # An imported external module can itself use SDK types. Only
            # its verified binding table supplies additional import names.
            ar p "$obj" module.bind | awk 'NR>1 && $1 ~ /^(clyth|c)-[a-z][a-z0-9-]*$/ {print "import " $1}' >> "$input"
        done
    fi
    "$prefix/libexec/stdlib-imports" "$input" "$lib/module-order.tsv" > "$work/stdlib.plan"
    while IFS=$'\t' read -r name deps digest requirements; do
        [[ "$name" =~ ^(clyth|c)-[a-z][a-z0-9-]*$ ]] || usage
        if [[ -n "${explicit[$name]+yes}" ]]; then continue; fi
        obj="$lib/compiled/$name.cmod"
        [[ "$(sha256sum < "$obj" | cut -d' ' -f1)" == "$digest" ]] ||
            { echo "clythc: damaged bundled module $name" >&2; return 1; }
        selected+=("$name=$obj")
    done < "$work/stdlib.plan"
    if (( ${#selected[@]} )); then
        python3 -I -B "$prefix/libexec/target-library.py" --check-modules "$work/target.json" "$work/stdlib.plan"
        bindings=("${selected[@]}" "${bindings[@]}")
    fi
}

# The debug companion links the same object list as the compiler. Reuse the
# import scan, transitive closure, module digests and target capability checks.
if [[ "$0" == "$BASH_SOURCE" ]]; then
    set -euo pipefail
    prefix=$(dirname "$(dirname "$(realpath "$0")")")
    source=$1; work=$2; shift 2
    usage() { echo "Invalid debugger module binding" >&2; exit 2; }
    bindings=("$@")
    resolve_stdlib
    for binding in "${bindings[@]}"; do printf '%s\0' "${binding#*=}"; done
fi
