#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Only for archives whose pinned SHA256 the caller has already verified.
set -Eeuo pipefail
export LC_ALL=C
[[ $# == 2 && -d $2 && ! -L $2 ]] || { echo 'Usage: source_archive.sh PINNED_ARCHIVE EMPTY_DIR' >&2; exit 1; }
[[ -z $(find "$2" -mindepth 1 -print -quit) ]] || { echo 'Destination is not empty' >&2; exit 1; }
# These source releases contain regular files/directories, no links or devices.
listing=$(tar -tzf "$1")
while IFS= read -r name; do
    [[ -n $name && $name != /* && /$name/ != */../* ]] || { echo 'Unsafe archive path' >&2; exit 1; }
done <<< "$listing"
types=$(tar -tvzf "$1")
while IFS= read -r entry; do
    [[ $entry == -* || $entry == d* ]] || { echo 'Links/special archive members rejected' >&2; exit 1; }
done <<< "$types"
tar -xzf "$1" --directory="$2" --no-same-owner --no-same-permissions