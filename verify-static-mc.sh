#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LC_ALL=C
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    echo 'Usage: verify-static-mc.sh TRUSTED_BINARY [NEW_REPORT_DIR]'; exit 0
fi
[[ $# -ge 1 && $# -le 2 ]] || { echo 'Expected binary and optional new report directory' >&2; exit 1; }
for tool in file readelf nm strings ldd sha256sum realpath; do
    command -v "$tool" >/dev/null || { echo "Missing command: $tool" >&2; exit 1; }
done
bin=$(realpath -e -- "$1")
[[ -f $bin && -x $bin ]] || { echo 'Expected executable regular file' >&2; exit 1; }
out=$(realpath -m -- "${2:-./artifacts/verify-$(date +%Y%m%d-%H%M%S)}")
[[ ! -e $out && ! -L $out ]] || { echo 'Report directory already exists' >&2; exit 1; }
mkdir -p -- "$(dirname -- "$out")"
mkdir -- "$out"
trap 'rc=$?; printf "%s\n" "$rc" > "$out/exit-code.txt"' EXIT
file -- "$bin" > "$out/file.txt"
readelf -hW "$bin" > "$out/elf-header.txt"
readelf -lW "$bin" > "$out/program-headers.txt"
readelf -dW "$bin" > "$out/dynamic.txt"
nm "$bin" > "$out/symbols.txt"
strings "$bin" > "$out/strings.txt"
sha256sum -- "$bin" > "$out/binary.sha256"
grep -q 'statically linked' "$out/file.txt"
if grep -Eq '^\s*(INTERP|DYNAMIC)\s' "$out/program-headers.txt"; then
    echo 'FAIL: INTERP or DYNAMIC program header' >&2; exit 1
fi
if grep -q '(NEEDED)' "$out/dynamic.txt"; then
    echo 'FAIL: DT_NEEDED entry' >&2; exit 1
fi
# These checks identify glibc, not its exact version. Unstripped input is required.
grep -q '__nss_files_functions' "$out/symbols.txt"
grep -q 'Fatal glibc error' "$out/strings.txt"
# Never run ldd on an untrusted binary. Readelf structural checks precede it.
set +e
ldd "$bin" > "$out/ldd.txt" 2>&1
rc=$?
set -e
printf '%s\n' "$rc" > "$out/ldd-exit.txt"
[[ $rc == 1 ]] && grep -q 'not a dynamic executable' "$out/ldd.txt"
echo "PASS: static glibc ELF; reports: $out"