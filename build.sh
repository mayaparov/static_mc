#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
usage() {
    cat <<'EOF'
Usage: build.sh [--work-dir NEW_DIR] [--jobs N] [--prepared-toolchain]
Install locked dependencies, fetch verified libiconv, build and verify static MC.
Requires Debian 13 amd64; run as a normal user. Default mode requires network and sudo.
With --prepared-toolchain, verify existing locked packages and skip all APT.
Provide the verified archive in the cache or preinstall curl and CA certificates.
Default output: $HOME/mc-static-build (must not exist).
Download cache: $HOME/mc-inputs/libiconv-1.18.tar.gz.
Keep the entire output directory at its original path after building.
EOF
}
work="$HOME/mc-static-build"
jobs=2
prepared=0
while (($#)); do
    case $1 in
        --work-dir|--jobs)
            (($# >= 2)) || die "Missing value for $1"
            case $1 in --work-dir) work=$2 ;; --jobs) jobs=$2 ;; esac
            shift 2 ;;
        --prepared-toolchain) prepared=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
[[ $jobs =~ ^[1-9][0-9]*$ ]] || die '--jobs must be a positive integer'
[[ -n $work ]] || die 'Empty work directory'
((EUID != 0)) || die 'Run as a normal user, not with sudo'
source /etc/os-release
[[ ${ID:-} == debian && ${VERSION_ID:-} == 13 ]] || die 'Supported build host: Debian 13'
[[ $(dpkg --print-architecture) == amd64 ]] || die 'Supported architecture: amd64'
work=$(realpath -m -- "$work")
[[ $work =~ ^/[a-zA-Z0-9_./-]+$ && $work != / ]] || die 'Work path must contain only ASCII letters, digits, / . _ -'
[[ ! -e $work && ! -L $work ]] || die 'Work directory already exists; choose --work-dir NEW_DIR'
bash "$ROOT/scripts/source_tree.sh" check
if ((prepared)); then
    bash "$ROOT/scripts/toolchain.sh" check
else
    command -v sudo >/dev/null || die 'sudo is required for dependency installation'
    # The user grants privileges only to APT, never to compilation or installation.
    bash "$ROOT/scripts/toolchain.sh" install
    sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl ca-certificates
fi

cache="$HOME/mc-inputs"
archive="$cache/libiconv-1.18.tar.gz"
expected=$(awk 'NR == 1 {print $1}' "$ROOT/checksums/libiconv.sha256")
[[ $expected =~ ^[0-9a-f]{64}$ ]] || die 'Invalid libiconv checksum manifest'
verify_archive() {
    local actual
    actual=$(sha256sum -- "$1")
    [[ ${actual%% *} == "$expected" ]]
}
if [[ -e $archive || -L $archive ]]; then
    [[ -f $archive && ! -L $archive ]] || die 'Cached libiconv must be a regular file, not a symlink'
    verify_archive "$archive" || die 'Cached libiconv SHA256 mismatch; remove the corrupt archive and retry'
else
    mkdir -p -- "$cache"
    download=$(mktemp "$cache/.libiconv-download.XXXXXX")
    trap 'rm -f -- "$download"' EXIT
    curl --fail --location --proto '=https' --proto-redir '=https' --tlsv1.2 \
        --retry 3 https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.18.tar.gz \
        --output "$download"
    verify_archive "$download" || die 'Downloaded libiconv SHA256 mismatch'
    mv -- "$download" "$archive"
    trap - EXIT
fi
bash "$ROOT/build-static-mc.sh" \
    --libiconv-archive "$archive" --work-dir "$work" --jobs "$jobs"
test "$(cat "$work/logs/exit-code.txt")" = 0
test "$(cat "$work/verification/exit-code.txt")" = 0
printf '\nBuild and static ELF verification passed. Run:\n  %q -u\n' "$work/install/bin/mc"