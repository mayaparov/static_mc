#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -Eeuo pipefail
export LANG=C.UTF-8 LC_ALL=C.UTF-8
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

usage() {
    cat <<'EOF'
Usage: build-static-mc.sh --work-dir NEW_DIR [OPTIONS]
  --install-deps   Install exact locked Debian dependencies using sudo apt-get.
  --source-archive FILE  Optional historical archive comparison (not required).
  --libiconv-archive FILE  Pinned GNU libiconv source (required for static builds).
  --jobs N         Parallel compilation jobs (default: 2).
  --patch-mode M   patched (default), vendored source; unpatched requires archive.
  --linkage M      static (default) or dynamic (comparison build).
  --with-included-gettext  Opt in to bundled gettext for the static vendored build.
  --clean-build    Remove known working source and build copies after successful verification.
  --cleanup        Minimal PTY install; implies --clean-build and removes packages newly
                   installed via --install-deps. Man pages and license materials go to
                   NEW_DIR/documentation. Physical Linux console requires the full install
                   (default or --clean-build, without --cleanup).
                   Cannot be combined with dynamic linkage and --install-deps.
                   Retains original source delivery and pinned archive, discards relinking objects.
                   Newly installed conditional external programs may disappear.
  -h, --help       Show help without changing the system.
Requires Debian 13 amd64 and toolchain/debian13-amd64.lock versions.
Run as a normal user, NOT with sudo. NEW_DIR must not exist; keep its install prefix after build:
the installed MC embeds NEW_DIR/install as its runtime data prefix.
EOF
}
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
archive= work= iconv_archive= jobs=2 install_deps=0 patch_mode=patched linkage=static bundled_gettext=0 clean_build=0 cleanup=0
while (($#)); do
    case "$1" in
        --source-archive|--work-dir|--jobs|--patch-mode|--linkage|--libiconv-archive)
            (($# >= 2)) || die "Missing value for $1"
            case "$1" in
                --source-archive) archive=$2 ;;
                --libiconv-archive) iconv_archive=$2 ;;
                --work-dir) work=$2 ;;
                --jobs) jobs=$2 ;;
                --patch-mode) patch_mode=$2 ;;
                --linkage) linkage=$2 ;;
            esac
            shift 2 ;;
        --install-deps) install_deps=1; shift ;;
        --with-included-gettext) bundled_gettext=1; shift ;;
        --clean-build) clean_build=1; shift ;;
        --cleanup) cleanup=1; clean_build=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown option: $1" ;;
    esac
done
[[ -n $work ]] || { usage >&2; exit 1; }
[[ $jobs =~ ^[1-9][0-9]*$ ]] || die '--jobs must be a positive integer'
[[ $patch_mode == patched || $patch_mode == unpatched ]] || die 'Invalid --patch-mode'
[[ $linkage == static || $linkage == dynamic ]] || die 'Invalid --linkage'
[[ $patch_mode == patched || -n $archive ]] || die 'Unpatched baseline requires --source-archive'
if ((bundled_gettext)); then
    [[ $linkage == static && $patch_mode == patched && -z $archive ]] ||
        die '--with-included-gettext requires static vendored patched source'
fi
if ((cleanup && install_deps)) && [[ $linkage == dynamic ]]; then
    die '--cleanup with --install-deps requires static linkage'
fi
source "$SCRIPT_DIR/scripts/cleanup.sh"
((EUID != 0)) || die 'Do not run the build as root; use --install-deps for apt'
[[ -r /etc/os-release ]] || die 'Cannot identify the operating system'
# shellcheck disable=SC1091
source /etc/os-release
[[ ${ID:-} == debian && ${VERSION_ID:-} == 13 ]] || die 'Supported build host: Debian 13'
[[ $(dpkg --print-architecture) == amd64 ]] || die 'Supported architecture: amd64'
for tool in realpath sha256sum; do
    command -v "$tool" >/dev/null || die "Missing prerequisite: $tool"
done
work=$(realpath -m -- "$work")
[[ ! -e $work && ! -L $work ]] || die 'Work directory already exists; choose a fresh directory'
# Legacy autotools does not reliably handle spaces/shell metacharacters in paths.
[[ $work =~ ^/[a-zA-Z0-9_./-]+$ ]] || die 'Work path must contain only ASCII letters, digits, / . _ -'
[[ $work != / ]] || die 'Invalid work directory'
expected=vendored
if [[ -n $archive ]]; then
    archive=$(realpath -e -- "$archive")
    [[ -f $archive ]] || die 'Source archive must be a regular file'
    expected=$(awk 'NR == 1 {print $1}' "$SCRIPT_DIR/checksums/sources.sha256")
    [[ $expected =~ ^[0-9a-f]{64}$ ]] || die 'Invalid source checksum manifest'
    actual=$(sha256sum -- "$archive")
    [[ ${actual%% *} == "$expected" ]] || die 'Archive SHA256 mismatch; no dependencies installed'
else
    bash "$SCRIPT_DIR/scripts/source_tree.sh" check
fi
if [[ $linkage == static ]]; then
    [[ -n $iconv_archive ]] || die 'Static build requires --libiconv-archive (no glibc gconv fallback)'
    iconv_archive=$(realpath -e -- "$iconv_archive")
    iconv_expected=$(awk 'NR == 1 {print $1}' "$SCRIPT_DIR/checksums/libiconv.sha256")
    iconv_actual=$(sha256sum -- "$iconv_archive")
    [[ ${iconv_actual%% *} == "$iconv_expected" ]] || die 'libiconv SHA256 mismatch'
fi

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
if ((install_deps)); then
    if ((cleanup)); then
        audit="$work/logs/package-cleanup"
        mkdir -- "$audit"
        package_audit_begin "$audit" || die 'Cannot capture package state before installation'
    fi
    if ((cleanup)); then
        bash "$SCRIPT_DIR/scripts/toolchain.sh" install --apt-archives "$audit/archives" > "$work/logs/apt-install.log" 2>&1
    else
        bash "$SCRIPT_DIR/scripts/toolchain.sh" install > "$work/logs/apt-install.log" 2>&1
    fi
    if ((cleanup)); then
        package_audit_after "$audit" || die 'Cannot capture package state after installation'
    fi
fi
bash "$SCRIPT_DIR/scripts/toolchain.sh" check
cp "$SCRIPT_DIR/toolchain/debian13-amd64.lock" "$work/logs/"
for tool in gcc make ar pkg-config msgfmt mawk file readelf nm strings ldd; do
    command -v "$tool" >/dev/null || die "Missing command: $tool"
done
dpkg-query -W > "$work/logs/packages-build.txt"
gcc --version
ld --version
make --version
if [[ -n $archive ]]; then
    if [[ $patch_mode == patched ]]; then
        command -v patch >/dev/null || die "Patched historical archive mode requires patch"
    fi
    bash "$SCRIPT_DIR/scripts/source_archive.sh" "$archive" "$work/source"
    mkdir "$work/source/nested"
    bash "$SCRIPT_DIR/scripts/source_archive.sh" "$work/source/mc-4.6.4-utf16-1.tar.gz" "$work/source/nested"
    mv "$work/source/nested/mc-4.6.4-utf16-1" "$work/source/"
    src="$work/source/mc-4.6.4-utf16-1"
else
    bash "$SCRIPT_DIR/scripts/source_tree.sh" copy "$work/source/mc"
    src="$work/source/mc"
fi
bash "$SCRIPT_DIR/scripts/source_tree.sh" snapshot "$src" > "$work/logs/source-before.sha256"
printf 'Patch mode: %s\nLinkage: %s\n' "$patch_mode" "$linkage"
sha256sum "$SCRIPT_DIR/patches/series" > "$work/logs/patches.sha256"
if [[ $patch_mode == patched && -n $archive ]]; then
    while IFS= read -r name; do
        [[ $name =~ ^[0-9][a-zA-Z0-9._-]+\.patch$ ]] || die 'Invalid patch series entry'
        sha256sum "$SCRIPT_DIR/patches/$name" >> "$work/logs/patches.sha256"
        patch --directory="$src" --batch --forward --fuzz=0 -p1 --dry-run \
            < "$SCRIPT_DIR/patches/$name" > "$work/logs/$name.check.log" 2>&1
        if grep -Ei 'offset|fuzz|FAILED|reversed|previously applied' "$work/logs/$name.check.log"; then
            die 'Patch does not apply exactly'
        fi
        patch --directory="$src" --batch --forward --fuzz=0 -p1 \
            < "$SCRIPT_DIR/patches/$name" > "$work/logs/$name.apply.log" 2>&1
    done < "$SCRIPT_DIR/patches/series"
fi
bash "$SCRIPT_DIR/scripts/source_tree.sh" snapshot "$src" > "$work/logs/source-patched.sha256"
cleanup_inventories=()
if ((clean_build)); then
    cleanup_source_inventory "$work" source "$work/logs/cleanup-source.tsv"
    cleanup_inventories+=("$work/logs/cleanup-source.tsv")
fi
unset CC CFLAGS CPPFLAGS LDFLAGS LIBS CPP GLIB_CONFIG PKG_CONFIG_PATH PKG_CONFIG_LIBDIR
unset CONFIG_SITE CONFIG_SHELL MAKEFLAGS MFLAGS CPATH C_INCLUDE_PATH LIBRARY_PATH
link_flags=
extra_libs='-lm -ldl'
if [[ $linkage == static ]]; then
    # The checksum is verified before extraction. Retain sources/build objects for
    # license compliance and relinking by default; no prebuilt third-party library is used.
    mkdir "$work/libiconv-source" "$work/libiconv-build"
    bash "$SCRIPT_DIR/scripts/source_archive.sh" "$iconv_archive" "$work/libiconv-source"
    if ((clean_build)); then
        cleanup_source_inventory "$work" libiconv-source "$work/logs/cleanup-libiconv-source.tsv"
        cleanup_inventories+=("$work/logs/cleanup-libiconv-source.tsv")
    fi
    cd "$work/libiconv-build"
    "$work/libiconv-source/libiconv-1.18/configure" \
        --prefix="$work/libiconv-install" --disable-shared --enable-static \
        --enable-extra-encodings --disable-nls > "$work/logs/libiconv-configure.log" 2>&1
    make -j"$jobs" > "$work/logs/libiconv-build.log" 2>&1
    make install > "$work/logs/libiconv-install.log" 2>&1
    # NUL delimiters preserve each argument exactly, including whitespace and newlines.
    # Store only this explicit command and its outputs, never the environment.
    compile_wrapper() {
        local name=$1 rc
        shift
        printf '%s\0' "$PWD" > "$work/logs/$name.cwd"
        printf '%s\0' "$@" > "$work/logs/$name.argv"
        if "$@" > "$work/logs/$name.stdout" 2> "$work/logs/$name.stderr"; then
            rc=0
        else
            rc=$?
        fi
        printf '%s\n' "$rc" > "$work/logs/$name.exit"
        cat "$work/logs/$name.stdout"
        cat "$work/logs/$name.stderr" >&2
        return "$rc"
    }
    compile_wrapper iconv-wrap gcc -Wall -Wextra -Werror -I"$work/libiconv-install/include" \
        -c "$SCRIPT_DIR/scripts/iconv-wrap.c" -o "$work/iconv-wrap.o"
    compile_wrapper wchar-wrap gcc -Wall -Wextra -Werror -I"$work/libiconv-install/include" \
        -c "$SCRIPT_DIR/scripts/wchar-wrap.c" -o "$work/wchar-wrap.o"
    export PKG_CONFIG='pkg-config --static'
    # GNU ld substitutes the output name for %, keeping each map beside its
    # executable and preventing parallel or later utility links overwriting it.
    link_flags="-static -Wl,--wrap=iconv_open,--wrap=iconv,--wrap=iconv_close -Wl,-Map=%.map"
    for function in mbrtowc mbrlen wcrtomb mbsrtowcs wcsrtombs mbstowcs wcstombs btowc __mbrtowc __wcrtomb __mbsrtowcs __wcsrtombs __btowc; do
        link_flags+=" -Wl,--wrap=$function"
    done
    extra_libs="$work/iconv-wrap.o $work/wchar-wrap.o $work/libiconv-install/lib/libiconv.a -lm -ldl"
else
    export PKG_CONFIG=pkg-config
fi
# Enable the private messages category only for the specifically qualified
# static libc archive.  Other builds do not compile this compatibility path.
private_messages_flags=
if [[ $linkage == static && $patch_mode == patched && -z $archive ]]; then
    libc_archive=$(gcc -print-file-name=libc.a)
    [[ -f $libc_archive && -r $libc_archive ]] || die 'Compiler-selected libc.a is unavailable'
    libc_archive=$(realpath -e -- "$libc_archive")
    sha256sum -- "$libc_archive" > "$work/logs/qualified-libc.sha256"
    libc_hash=$(awk 'NR == 1 {print $1}' "$work/logs/qualified-libc.sha256")
    [[ $libc_hash == 679612af043ab6a3eb9af24136b8d0c9ba1e10114f047271386ee7fa37031326 ]] || \
        die 'Compiler-selected libc.a does not match qualified private locale ABI'
    private_messages_flags=-DMC_PRIVATE_MESSAGES_QUALIFIED=1
fi
cd -- "$work/build"
configure_gettext=()
if ((bundled_gettext)); then
    configure_gettext+=(--with-included-gettext)
fi
"$src/configure" --prefix="$work/install" --with-screen=slang "${configure_gettext[@]}" \
    CPPFLAGS="-I$src/src $private_messages_flags" LDFLAGS="$link_flags" LIBS="$extra_libs" \
    > "$work/logs/configure.log" 2>&1
if ((bundled_gettext)); then
    # Rename colliding internal gettext names only for bundled intl objects.
    # Check the generated assignment exactly once before changing the file.
    intl_makefile="$work/build/intl/Makefile"
    [[ -f $intl_makefile ]] || die 'Missing generated intl/Makefile'
    if ! awk '
        /^CPPFLAGS[[:space:]]*=/ { count++ }
        END { if (count != 1) exit 1 }
    ' "$intl_makefile"; then
        die 'Expected exactly one CPPFLAGS assignment in intl/Makefile'
    fi
    namespace_flags='-D_nl_expand_alias=mc_bundled_nl_expand_alias -D_nl_explode_name=mc_bundled_nl_explode_name -D_nl_find_domain=mc_bundled_nl_find_domain -D_nl_find_msg=mc_bundled_nl_find_msg -D_nl_load_domain=mc_bundled_nl_load_domain -D_nl_make_l10nflist=mc_bundled_nl_make_l10nflist -D_nl_msg_cat_cntr=mc_bundled_nl_msg_cat_cntr -D_nl_normalize_codeset=mc_bundled_nl_normalize_codeset'
    awk -v flags="$namespace_flags" '
        /^CPPFLAGS[[:space:]]*=/ { $0 = $0 " " flags }
        { print }
    ' "$intl_makefile" > "$intl_makefile.tmp"
    mv -- "$intl_makefile.tmp" "$intl_makefile"
fi
make -j"$jobs" > "$work/logs/build.log" 2>&1
if ((cleanup)); then
    [[ ! -e $work/install && ! -L $work/install ]] ||
        die 'Install prefix already exists before installation; refusing PTY cleanup'
fi
make install > "$work/logs/install.log" 2>&1
bash "$SCRIPT_DIR/scripts/source_tree.sh" snapshot "$src" > "$work/logs/source-after.sha256"
if [[ $linkage == static ]]; then
    "$SCRIPT_DIR/verify-static-mc.sh" "$work/install/bin/mc" "$work/verification"
    if ((clean_build)); then
        [[ $(cat "$work/verification/exit-code.txt") == 0 ]] || die 'Verification not confirmed'
    fi
    for symbol in __wrap_iconv_open __wrap_iconv __wrap_iconv_close libiconv_open libiconv libiconv_close; do
        grep -Eq " [Tt] $symbol$" "$work/verification/symbols.txt" || die "Missing static codec symbol: $symbol"
    done
else
    mkdir "$work/verification"
    file "$work/install/bin/mc" > "$work/verification/file.txt"
    readelf -l -d "$work/install/bin/mc" > "$work/verification/readelf.txt"
    ldd "$work/install/bin/mc" > "$work/verification/ldd.txt"
    grep -q INTERP "$work/verification/readelf.txt" || die 'Missing dynamic interpreter'
fi
sha256sum "$work/install/bin/mc" > "$work/logs/binary.sha256"
if ((cleanup)); then
    cleanup_pty_install "$work" "$src" "$SCRIPT_DIR" "$linkage" > "$work/logs/pty-cleanup.log" 2>&1 ||
        die 'PTY install cleanup failed; see logs/pty-cleanup.log'
    printf 'Minimal PTY profile selected. Man pages and licenses: %s/documentation\n' "$work"
    printf 'Physical Linux console requires a full install without --cleanup.\n'
fi
if ((clean_build)); then
    # Build artifact cleanup never removes final install, logs or verification.
    cd -- "$work"
    cleanup_build "$work" "$SCRIPT_DIR/scripts/cleanup-artifacts.txt" "${cleanup_inventories[@]}" > "$work/logs/clean-build.log" 2>&1 ||
        die 'Build artifact cleanup failed; see logs/clean-build.log'
fi
if ((cleanup && install_deps)); then
    package_cleanup "$audit" "$SCRIPT_DIR/toolchain/debian13-amd64.lock" > "$audit/cleanup.log" 2>&1 ||
        die 'Package cleanup failed; see logs/package-cleanup/cleanup.log'
fi
printf 'PASS: %s/install/bin/mc\nKeep the entire install prefix at this path.\n' "$work"
