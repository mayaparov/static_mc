#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LC_ALL=C
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
snapshot() (
    cd -- "$1"
    # Do not follow links or silently ignore special files.
    [[ -z $(find . ! -type d ! -type f -print -quit) ]] || die 'Links/special files in source tree'
    find . -type f -print0 | sort -z | xargs -0 -r sha256sum --
)
verify() (
    cd -- "$ROOT"
    [[ -d vendor/mc && ! -L vendor/mc ]] || die 'Missing source directory'
    [[ -z $(find vendor/mc ! -type d ! -type f -print -quit) ]] || die 'Links/special files in source tree'
    # Compare the entire file set as well as hashes: sha256sum -c alone misses extras.
    actual=$(find vendor/mc -type f -print0 | sort -z | xargs -0 -r sha256sum --)
    expected=$(sort -k2 -- checksums/mc-files.sha256)
    [[ -n $expected && $actual == "$expected" ]] || die 'Vendored source file set or SHA256 mismatch'
)
case ${1:-} in
    check) [[ $# == 1 ]] || die 'check takes no destination'; verify ;;
    copy)
        [[ $# == 2 && ! -e $2 && ! -L $2 ]] || die 'copy requires a new destination'
        verify
        cp -R -- "$ROOT/vendor/mc" "$2"
        find "$2" -type f -exec touch -d @0 -- {} +
        ;;
    snapshot) [[ $# == 2 ]] || die 'snapshot requires a source directory'; snapshot "$2"; exit ;;
    *) die 'Usage: source_tree.sh check | copy NEW_DIR | snapshot SOURCE_DIR' ;;
esac
printf 'PASS: vendored MC source manifest\n'