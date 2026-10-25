#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Standalone helper tests: Bash and Debian base utilities only.
set -Eeuo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
mkdir -p "$temp/scripts" "$temp/checksums" "$temp/vendor/mc" "$temp/toolchain" "$temp/bin"
cp "$ROOT"/scripts/{source_tree,source_archive,toolchain}.sh "$temp/scripts/"
reject() { if "$@" > "$temp/rejection.log" 2>&1; then echo "Expected failure: $*" >&2; exit 1; fi; }
printf original > "$temp/vendor/mc/file"
(cd "$temp" && sha256sum vendor/mc/file > checksums/mc-files.sha256)
bash "$temp/scripts/source_tree.sh" check
bash "$temp/scripts/source_tree.sh" copy "$temp/copied"
cmp "$temp/copied/file" "$temp/vendor/mc/file"
[[ $(stat -c %Y "$temp/copied/file") == 0 ]]
reject bash "$temp/scripts/source_tree.sh" copy "$temp/copied"
printf changed > "$temp/vendor/mc/file"
reject bash "$temp/scripts/source_tree.sh" check
printf original > "$temp/vendor/mc/file"
touch "$temp/vendor/mc/extra"
reject bash "$temp/scripts/source_tree.sh" check
rm "$temp/vendor/mc/extra"
ln -s file "$temp/vendor/mc/extra"
reject bash "$temp/scripts/source_tree.sh" check
rm "$temp/vendor/mc/extra"
rm "$temp/vendor/mc/file"
reject bash "$temp/scripts/source_tree.sh" check
printf 'example=1.2\n' > "$temp/toolchain/debian13-amd64.lock"
printf '#!/bin/bash\nprintf "install ok installed\\t1.2"\n' > "$temp/bin/dpkg-query"
chmod +x "$temp/bin/dpkg-query"
PATH="$temp/bin:$PATH" bash "$temp/scripts/toolchain.sh" check
printf 'example=1.3\n' > "$temp/toolchain/debian13-amd64.lock"
reject env PATH="$temp/bin:$PATH" bash "$temp/scripts/toolchain.sh" check
for text in '' $'example=1\nexample=2' 'pkg;bad=1'; do
    printf '%s\n' "$text" > "$temp/toolchain/debian13-amd64.lock"
    reject bash "$temp/scripts/toolchain.sh" check
done
mkdir "$temp/tar-source" "$temp/unpack"
printf data > "$temp/tar-source/file"
tar -czf "$temp/good.tar.gz" -C "$temp/tar-source" file
bash "$temp/scripts/source_archive.sh" "$temp/good.tar.gz" "$temp/unpack"
cmp "$temp/tar-source/file" "$temp/unpack/file"
reject bash "$temp/scripts/source_archive.sh" "$temp/good.tar.gz" "$temp/unpack"
rm "$temp/unpack/file"
tar -czf "$temp/escape.tar.gz" --transform='s|^file$|../escape|' -C "$temp/tar-source" file
reject bash "$temp/scripts/source_archive.sh" "$temp/escape.tar.gz" "$temp/unpack"
ln -s file "$temp/tar-source/link"
tar -czf "$temp/link.tar.gz" -C "$temp/tar-source" link
reject bash "$temp/scripts/source_archive.sh" "$temp/link.tar.gz" "$temp/unpack"
[[ ! -e $temp/escape ]]
echo 'PASS: Bash helper tests (source tampering, locks, archive safety)'