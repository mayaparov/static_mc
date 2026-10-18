#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

usage() {
    cat <<'EOF'
Usage: build-static-mc.sh --source-archive FILE --work-dir NEW_DIR [OPTIONS]
  --install-deps   Install Debian build dependencies using sudo apt-get.
  --jobs N         Parallel compilation jobs (default: 2).
  -h, --help       Show help without changing the system.
Requires Debian 13 amd64 and the exact archive listed in checksums/sources.sha256.
Run as a normal user, NOT with sudo. NEW_DIR must not exist; keep it after build:
the installed MC embeds NEW_DIR/install as its runtime data prefix.
EOF
}
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
archive= work= jobs=2 install_deps=0
while (($#)); do
    case "$1" in
        --source-archive|--work-dir|--jobs)
            (($# >= 2)) || die "Missing value for $1"
            case "$1" in
                --source-archive) archive=$2 ;;
                --work-dir) work=$2 ;;
                --jobs) jobs=$2 ;;
            esac
            shift 2 ;;
        --install-deps) install_deps=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
[[ -n $archive && -n $work ]] || { usage >&2; exit 1; }
[[ $jobs =~ ^[1-9][0-9]*$ ]] || die '--jobs must be a positive integer'
((EUID != 0)) || die 'Do not run the build as root; use --install-deps for apt'
[[ -r /etc/os-release ]] || die 'Cannot identify the operating system'
# shellcheck disable=SC1091
source /etc/os-release
[[ ${ID:-} == debian && ${VERSION_ID:-} == 13 ]] || die 'Supported build host: Debian 13'
[[ $(dpkg --print-architecture) == amd64 ]] || die 'Supported architecture: amd64'
for tool in realpath sha256sum python3; do
    command -v "$tool" >/dev/null || die "Missing prerequisite: $tool"
done
archive=$(realpath -e -- "$archive")
work=$(realpath -m -- "$work")
[[ -f $archive ]] || die 'Source archive must be a regular file'
[[ ! -e $work && ! -L $work ]] || die 'Work directory already exists; choose a fresh directory'
# Legacy autotools does not reliably handle spaces/shell metacharacters in paths.
[[ $work =~ ^/[a-zA-Z0-9_./-]+$ ]] || die 'Work path must contain only ASCII letters, digits, / . _ -'
[[ $work != / ]] || die 'Invalid work directory'
expected=$(awk 'NR == 1 {print $1}' "$SCRIPT_DIR/checksums/sources.sha256")
[[ $expected =~ ^[0-9a-f]{64}$ ]] || die 'Invalid source checksum manifest'
actual=$(sha256sum -- "$archive")
[[ ${actual%% *} == "$expected" ]] || die 'Archive SHA256 mismatch; no dependencies installed'

# mkdir is deliberately non-recursive for the final component: refuse a concurrent run.
mkdir -p -- "$(dirname -- "$work")"
mkdir -- "$work"
mkdir -- "$work/logs" "$work/source" "$work/build"
exec > >(tee "$work/logs/driver.log") 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$work/logs/exit-code.txt"; if ((rc)); then printf "FAILED: see %s/logs\n" "$work" >&2; fi' EXIT
date -Is
printf 'Archive: %s\nSHA256: %s\nWork: %s\n' "$archive" "$expected" "$work"
cat /etc/os-release
uname -a
dpkg-query -W > "$work/logs/packages-before.txt"
deps=(gcc make binutils libc6-dev libgcc-14-dev pkgconf libglib2.0-dev
      libsysprof-capture-4-dev libpcre2-dev libgpm-dev libslang2-dev
      gettext perl mawk file python3)
if ((install_deps)); then
    command -v sudo >/dev/null || die 'sudo is required by --install-deps'
    sudo apt-get update > "$work/logs/apt-update.log" 2>&1
    sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        "${deps[@]}" > "$work/logs/apt-install.log" 2>&1
fi
for package in "${deps[@]}"; do
    status=$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null) || die "Missing package: $package; use --install-deps"
    [[ $status == 'install ok installed' ]] || die "Package not installed: $package"
done
for tool in gcc make ar pkg-config msgfmt perl mawk file readelf nm strings ldd; do
    command -v "$tool" >/dev/null || die "Missing command: $tool"
done
dpkg-query -W > "$work/logs/packages-build.txt"
gcc --version
ld --version
make --version
python3 "$SCRIPT_DIR/scripts/source_archive.py" "$archive" "$work/source"
src="$work/source/mc-4.6.4-utf16-1"
python3 "$SCRIPT_DIR/scripts/source_archive.py" --snapshot "$src" > "$work/logs/source-before.json"
cd -- "$work/build"
unset CC CFLAGS CPPFLAGS LDFLAGS LIBS CPP GLIB_CONFIG PKG_CONFIG_PATH PKG_CONFIG_LIBDIR
unset CONFIG_SITE CONFIG_SHELL MAKEFLAGS MFLAGS CPATH C_INCLUDE_PATH LIBRARY_PATH
export PKG_CONFIG='pkg-config --static'
"$src/configure" --prefix="$work/install" --with-screen=slang \
    CPPFLAGS="-I$src/src" LDFLAGS=-static LIBS='-lm -ldl' \
    > "$work/logs/configure.log" 2>&1
make -j"$jobs" > "$work/logs/build.log" 2>&1
make install > "$work/logs/install.log" 2>&1
python3 "$SCRIPT_DIR/scripts/source_archive.py" --snapshot "$src" > "$work/logs/source-after.json"
"$SCRIPT_DIR/verify-static-mc.sh" "$work/install/bin/mc" "$work/verification"
printf 'PASS: %s/install/bin/mc\nKeep the entire install prefix at this path.\n' "$work"