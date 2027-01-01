# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
# Invoked before ordinary argument routing, only for clyth[c] build --debug.
build_debug() {
    local root source="" output=app arg entry
    local -a options=()
    root=$(realpath "$sdk/../../../..")
    while (( $# )); do
        arg=$1; shift
        case "$arg" in
            --debug) ;;
            -o) [[ $# -gt 0 ]] || return 2; output=$1; shift ;;
            --module|--debug-module|--watch|--line) [[ $# -gt 0 ]] || return 2; options+=("$arg" "$1"); shift ;;
            --no-source|--attachable) options+=("$arg") ;;
            -*) echo "Unsupported debug option: $arg" >&2; return 2 ;;
            *) if [[ -n "$source" ]]; then echo 'Select one source or project' >&2; return 2; fi; source=$arg ;;
        esac
    done
    source=${source:-.}
    if [[ -d "$source" ]]; then
        if [[ -f "$source/sources.txt" ]]; then
            exec "$root/bin/cdb-build-debug" "$source" "${options[@]}" --compiler "$sdk/bin/clythc" -o "$output" --refresh
        else
            entry=$(python3 -I -B "$sdk/libexec/target-library.py" --project-entry "$source")
        fi
        source=$(realpath -e -- "$source")
        entry=$(realpath -e -- "$source/$entry")
        [[ "$entry" == "$source/"* ]] || return 2
        source=$entry
    fi
    exec "$root/bin/cdb-build-debug" "$source" "${options[@]}" --compiler "$sdk/bin/clythc" -o "$output" --refresh
}
build_debug "${@:2}"
