#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LC_ALL=C
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
snapshot() (
 cd -- "$1"
 [[ -z $(find . ! -type d ! -type f -print -quit) ]] || die 'Links/special files in source tree'
 find . -type f -print0 | sort -z | xargs -0 -r sha256sum --
)
verify() (
 cd -- "$ROOT"
 local n root expected actual
 [[ -s checksums/mc-files.sha256 ]] || die 'Empty source manifest'
 while IFS= read -r n; do
  [[ $n != /* && $n != *'..'* && -f $n && ! -L $n ]] || die "Invalid source path: $n"
 done < <(cut -c 67- checksums/mc-files.sha256)
 sha256sum --status -c checksums/mc-files.sha256 || die 'Source hash mismatch'
 while IFS= read -r root; do
  [[ -L $root ]] && die 'Source symlink'
  if [[ -d $root ]]; then
   [[ -z $(find "$root" ! -type d ! -type f -print -quit) ]] || die 'Source link or special file'
   expected=$(cut -c 67- checksums/mc-files.sha256 | grep -F "$root/" | sort)
   actual=$(find "$root" -type f -print | sort)
   [[ $expected == "$actual" ]] || die "Source file set mismatch: $root"
  fi
 done < <(cut -c 67- checksums/mc-files.sha256 | cut -d/ -f1 | sort -u)
)
case ${1:-} in
 check) [[ $# == 1 ]] || die 'check takes no destination'; verify ;;
 copy) [[ $# == 2 && ! -e $2 && ! -L $2 ]] || die 'copy requires a new destination'; verify; mkdir -p -- "$2"; (cd "$ROOT"; cut -c 67- checksums/mc-files.sha256 | tar -cf - -T -) | tar -xf - -C "$2"; find "$2" -type f -exec touch -d @0 -- {} + ;;
 snapshot) [[ $# == 2 ]] || die 'snapshot requires a source directory'; snapshot "$2"; exit ;;
 *) die 'Usage: source_tree.sh check | copy NEW_DIR | snapshot SOURCE_DIR' ;;
esac
printf 'PASS: MC source manifest\n'
