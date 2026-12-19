#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
usage() {
    cat <<'EOF'
Usage: build.sh [--work-dir NEW_DIR] [--jobs N] [--prepared-toolchain] [--with-included-gettext] [--clean-build|--cleanup]
Install locked dependencies, fetch verified libiconv, build and verify static MC.
Requires Debian 13 amd64; run as a normal user. Default mode requires network and sudo.
With --prepared-toolchain, verify existing locked packages and skip all APT.
Provide the verified archive in the cache or preinstall curl and CA certificates.
Default output: $HOME/mc-static-build (must not exist).
Download cache: $HOME/mc-inputs/libiconv-1.18.tar.gz.
Keep the install prefix at its original path after building.
--clean-build removes known temporary source and build copies after verification.
--cleanup also selects a minimal PTY install and removes only newly installed
build packages (unless prepared mode). Man pages and license materials are kept
in NEW_DIR/documentation outside install. For a physical Linux console, use the
full install without --cleanup (default or --clean-build).
Both opt-ins discard relinking objects; keep original source delivery and pinned
archive/cache for correspondence. Keep default mode if relinking objects are needed.
Conditional external programs newly installed by APT may no longer be available.
EOF
}
work="$HOME/mc-static-build"
jobs=2
prepared=0
clean_build=0 cleanup=0 bundled=0
while (($#)); do
    case $1 in
        --work-dir|--jobs)
            (($# >= 2)) || die "Missing value for $1"
            case $1 in --work-dir) work=$2 ;; --jobs) jobs=$2 ;; esac
            shift 2 ;;
        --prepared-toolchain) prepared=1; shift ;;
        --with-included-gettext) bundled=1; shift ;;
        --clean-build) clean_build=1; shift ;;
        --cleanup) cleanup=1; clean_build=1; shift ;;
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
source "$ROOT/scripts/cleanup.sh"
cache="$HOME/mc-inputs"
archive="$cache/libiconv-1.18.tar.gz"
expected=$(awk 'NR == 1 {print $1}' "$ROOT/checksums/libiconv.sha256")
[[ $expected =~ ^[0-9a-f]{64}$ ]] || die 'Invalid libiconv checksum manifest'
verify_archive() {
    local actual
    actual=$(sha256sum -- "$1")
    [[ ${actual%% *} == "$expected" ]]
}
cache_verified=0
if ((cleanup)); then
    # Avoid touching APT when an existing cache is unusable, and avoid fetching
    # tools when the verified archive is already present.
    if [[ -e $archive || -L $archive ]]; then
        [[ -f $archive && ! -L $archive ]] || die 'Cached libiconv must be a regular file, not a symlink'
        verify_archive "$archive" || die 'Cached libiconv SHA256 mismatch; remove the corrupt archive and retry'
        cache_verified=1
    fi
fi
audit= apt_archives=
if ((cleanup && !prepared)); then
    mkdir -p -- "$(dirname -- "$work")"
    audit=$(mktemp -d "$(dirname -- "$work")/.mc-package-cleanup.XXXXXX")
    printf 'Package audit directory (retained even on failure): %s\n' "$audit"
    apt_archives=$(mktemp -d /tmp/mc-apt-archives.XXXXXXXXXX)
    package_audit_begin "$audit" "$apt_archives" || die 'Cannot prepare archives or capture package state before installation'
fi
if ((prepared)); then
    bash "$ROOT/scripts/toolchain.sh" check
else
    command -v sudo >/dev/null || die 'sudo is required for dependency installation'
    # The user grants privileges only to APT, never to compilation or installation.
    if [[ -n $audit ]]; then
        bash "$ROOT/scripts/toolchain.sh" install --apt-archives "$apt_archives" > "$audit/toolchain-install.log" 2>&1
        if ((cache_verified)); then
            printf 'Verified cached archive; download tools not requested\n' > "$audit/download-tools-install.log"
        else
            package_snapshot "$audit/locked" || die 'Cannot capture package state after locked installation'
            download_tools=()
            for id in curl:amd64 ca-certificates:all; do
                status=$(awk -F '\t' -v id="$id" '$1 == id {print $3}' "$audit/locked")
                case "$status" in
                    *' ok installed') ;;
                    '') download_tools+=("${id%:*}") ;;
                    *) die "Existing download-tool record is not installed: $id" ;;
                esac
            done
            if ((${#download_tools[@]})); then
                sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y -o "Dir::Cache::archives=$apt_archives" --no-install-recommends --no-upgrade "${download_tools[@]}" > "$audit/download-tools-install.log" 2>&1
            else
                printf 'Download tools already installed; no APT request\n' > "$audit/download-tools-install.log"
            fi
        fi
        package_audit_after "$audit" "$apt_archives" || die 'Cannot capture package state after installation'
    else
        bash "$ROOT/scripts/toolchain.sh" install
        sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends curl ca-certificates
    fi
fi

if [[ -e $archive || -L $archive ]]; then
    [[ -f $archive && ! -L $archive ]] || die 'Cached libiconv must be a regular file, not a symlink'
    verify_archive "$archive" || die 'Cached libiconv SHA256 mismatch; remove the corrupt archive and retry'
else
    ((cache_verified == 0)) || die 'Verified cached archive disappeared during dependency preparation'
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
inner_args=()
if ((cleanup)); then inner_args+=(--cleanup); elif ((clean_build)); then inner_args+=(--clean-build); fi
if ((bundled)); then inner_args+=(--with-included-gettext); fi
bash "$ROOT/build-static-mc.sh" \
    --libiconv-archive "$archive" --work-dir "$work" --jobs "$jobs" "${inner_args[@]}"
test "$(cat "$work/logs/exit-code.txt")" = 0
test "$(cat "$work/verification/exit-code.txt")" = 0
if [[ -n $audit ]]; then
    # Keep the audit in the work/logs tree, including on package cleanup failure.
    mv -T -- "$audit" "$work/logs/package-cleanup"
    audit="$work/logs/package-cleanup"
    package_cleanup "$audit" "$ROOT/toolchain/debian13-amd64.lock" "$apt_archives" > "$audit/cleanup.log" 2>&1 ||
        die "Package cleanup failed; see $audit/cleanup.log"
fi
printf '\nBuild and static ELF verification passed. Run:\n  %q -u\n' "$work/install/bin/mc"
