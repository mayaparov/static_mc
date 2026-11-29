#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LC_ALL=C
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
apt_options=()
if [[ $# == 3 && $1 == install && $2 == --apt-archives && -d $3 && ! -L $3 ]]; then
    mode=install
    apt_options=(-o "Dir::Cache::archives=$3")
elif [[ $# == 2 && $1 == snapshot-install && $2 == --disposable-debian13-vm ]]; then
    mode=snapshot-install
elif [[ $# == 1 && ($1 == check || $1 == install) ]]; then
    mode=$1
else
    echo 'Usage: toolchain.sh check|install|snapshot-install --disposable-debian13-vm' >&2
    exit 1
fi
declare -a entries=()
declare -A seen=()
while IFS= read -r line || [[ -n $line ]]; do
    [[ -n $line && $line != \#* ]] || continue
    [[ $line =~ ^[a-z0-9][a-z0-9+.:\-]*=[A-Za-z0-9.+:~\-]+$ ]] || { echo "Invalid lock entry: $line" >&2; exit 1; }
    name=${line%%=*}
    [[ ! ${seen[$name]+present} ]] || { echo "Duplicate package: $name" >&2; exit 1; }
    seen[$name]=1
    entries+=("$line")
done < "$ROOT/toolchain/debian13-amd64.lock"
((${#entries[@]})) || { echo 'Empty toolchain lock' >&2; exit 1; }
if [[ $mode == install ]]; then
    sudo apt-get "${apt_options[@]}" update
    sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y "${apt_options[@]}" --no-install-recommends "${entries[@]}"
elif [[ $mode == snapshot-install ]]; then
    source "$ROOT/scripts/snapshot-toolchain.sh"
    snapshot_install "${entries[@]}"
fi
failed=0
for line in "${entries[@]}"; do
    name=${line%%=*}; version=${line#*=}
    actual=$(dpkg-query -W '-f=${Status}\t${Version}' "$name" 2>/dev/null) || actual='not installed'
    if [[ $actual != $'install ok installed\t'"$version" ]]; then
        printf 'Lock mismatch: %s: expected %s; found %s\n' "$name" "$version" "$actual" >&2
        failed=1
    fi
done
((failed == 0)) || exit 1
printf 'PASS: %s exact Debian package versions\n' "${#entries[@]}"