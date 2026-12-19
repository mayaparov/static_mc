#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Sourced by drivers: no work is performed on import.
cleanup_error() { printf 'Cleanup: %s\n' "$*" >&2; return 1; }

# Capture only the work source copies created by this invocation, before build.
cleanup_source_inventory() {
    local work=$1 tree=$2 out=$3
    (cd -- "$work" && find -P "$tree" -printf '%y\t%p\n') > "$out"
}

cleanup_build() {
    local work=$1 list=$2 rel path kind parent source_list entries
    local -a files=() dirs=() provenance=()
    local -A seen=()
    [[ -d $work && ! -L $work && $(realpath -e -- "$work") == "$work" ]] ||
        { cleanup_error 'Invalid owned work directory'; return 1; }
    [[ -r $list ]] || { cleanup_error 'Missing artifact list'; return 1; }
    entries="$work/logs/cleanup-paths.tsv"
    cat -- "$list" > "$entries" || return 1
    shift 2
    for source_list in "$@"; do
        cat -- "$source_list" >> "$entries" || return 1
    done
    # Exact paths only; validate all existing paths before any unlink.
    while IFS=$'\t' read -r kind rel; do
        [[ -n $kind && $kind != \#* ]] || continue
        [[ $rel =~ ^(build|source|libiconv-build|libiconv-source|libiconv-install)(/[a-zA-Z0-9_./+@~-]+)?$ ||
           $rel == iconv-wrap.o || $rel == wchar-wrap.o ]] &&
           [[ /$rel/ != */../* && /$rel/ != */./* && $rel != *//* ]] ||
            { cleanup_error "Invalid artifact path: $rel"; return 1; }
        if [[ ${seen[$rel]+present} ]]; then
            [[ ${seen[$rel]} == "$kind" ]] || { cleanup_error "Conflicting artifact type: $rel"; return 1; }
            continue
        fi
        seen[$rel]=$kind
        path="$work/$rel"
        if [[ ! -e $path && ! -L $path ]]; then continue; fi
        parent=${path%/*}
        [[ $(realpath -e -- "$parent") == "$parent" ]] ||
            { cleanup_error "Unexpected artifact parent: $rel"; return 1; }
        case $kind in
            d) [[ -d $path && ! -L $path ]] || { cleanup_error "Unexpected directory: $rel"; return 1; }
               dirs+=("$rel") ;;
            f|l)
                if [[ $kind == f ]]; then
                    [[ -f $path && ! -L $path ]] || { cleanup_error "Unexpected file: $rel"; return 1; }
                    case "$rel" in
                        build/*.map|build/*Makefile|build/*config.h|build/*config.log|build/*config.status|libiconv-build/*Makefile|libiconv-build/*config.h|libiconv-build/*config.log|libiconv-build/*config.status|libiconv-build/*.la|libiconv-install/*.la)
                            provenance+=("$rel") ;;
                    esac
                else
                    [[ -L $path ]] || { cleanup_error "Unexpected symlink: $rel"; return 1; }
                fi
                files+=("$rel") ;;
            *) cleanup_error "Unknown artifact type: $kind"; return 1 ;;
        esac
    done < "$entries" || return 1

    # Preserve useful configuration, link maps and metadata at their relative
    # paths. Keep unknown paths in place, including unknown descendants.
    if ((${#provenance[@]})); then
        mkdir -- "$work/logs/build-provenance" || return 1
        for rel in "${provenance[@]}"; do
            (cd -- "$work" && cp -p --parents -- "$rel" "$work/logs/build-provenance/") || return 1
        done
    fi
    for rel in "${files[@]}"; do
        path="$work/$rel"
        if [[ -L $path ]]; then
            printf 'symlink %s -> %s\n' "$rel" "$(readlink -- "$path")" || return 1
        else
            sha256sum -- "$path" || return 1
        fi
        rm -- "$path" || return 1
    done
    # Reverse bytewise sort ensures descendants precede parents.
    printf '%s\n' "${dirs[@]}" | LC_ALL=C sort -r > "$work/logs/cleanup-directories.txt" || return 1
    while IFS= read -r rel; do
        [[ -n $rel ]] || continue
        path="$work/$rel"
        entries=$(find -P "$path" -mindepth 1 -maxdepth 1 -print -quit) || return 1
        if [[ -n $entries ]]; then
            printf 'Preserved directory with unknown content: %s\n' "$rel"
        else
            rmdir -- "$path" || return 1
        fi
    done < "$work/logs/cleanup-directories.txt" || return 1
}

# Query every package record, not just names or default architecture.
# Reject malformed, duplicate or intermediate records and command failures.
package_snapshot() {
    local out=$1
    LC_ALL=C dpkg-query -W '-f=${Package}\t${Architecture}\t${Version}\t${Status}\n' > "$out.raw" || return 1
    [[ $(tail -c 1 "$out.raw" | od -An -tu1) =~ ^[[:space:]]*10$ ]] ||
        { cleanup_error 'Incomplete package snapshot'; return 1; }
    # A second query detects a changing database or inconsistent partial output.
    LC_ALL=C dpkg-query -W '-f=${Package}\t${Architecture}\t${Version}\t${Status}\n' > "$out.repeat" || return 1
    cmp -s "$out.raw" "$out.repeat" || { cleanup_error 'Inconsistent package snapshot'; return 1; }
    LC_ALL=C awk -F '\t' '
      NF != 4 || $1 !~ /^[a-z0-9][a-z0-9+.-]+$/ ||
      $2 !~ /^[a-z0-9][a-z0-9-]*$/ || $3 !~ /^[0-9][A-Za-z0-9.+:~-]*$/ ||
      $4 !~ /^(unknown|install|hold|deinstall|purge) ok (installed|config-files|not-installed)$/ { bad=1; next }
      seen[$1 ":" $2]++ { bad=1; next }
      { print $1 ":" $2 "\t" $3 "\t" $4; if ($4 ~ / installed$/) installed++ }
      END { if (bad || !installed) exit 1 }
    ' "$out.raw" > "$out.unsorted" || return 1
    LC_ALL=C sort "$out.unsorted" > "$out"
}

# Isolate downloads from the global archives directory. Never clean global APT.
package_archive_identity() {
    local dir=$1
    [[ -d $dir && ! -L $dir && -O $dir && $(realpath -e -- "$dir") == "$dir" ]] || return 1
    stat -c '%d:%i' -- "$dir"
}

package_check_archive_identity() {
    local audit=$1 dir=$2 identity
    [[ $dir != "$audit/archives" ]] || return 0
    identity=$(package_archive_identity "$dir") || return 1
    [[ $dir == "$(<"$audit/archive-path")" && $identity == "$(<"$audit/archive-identity")" ]] ||
        { cleanup_error 'Private APT archive directory changed'; return 1; }
}

package_audit_begin() {
    local audit=$1 dir=${2:-"$1/archives"}
    if (($# == 2)); then
        printf '%s\n' "$dir" > "$audit/archive-path" || return 1
        package_archive_identity "$dir" > "$audit/archive-identity" || return 1
        # Let APT's sandbox traverse to its own partial directory, without listing the cache.
        chmod 0711 -- "$dir" || return 1
    fi
    package_snapshot "$audit/before" || return 1
    package_marks "$audit/before" "$audit/before.marks" || return 1
    if (($# == 1)); then
        mkdir -- "$dir" || return 1
        printf '%s\n' "$dir" > "$audit/archive-path" || return 1
    fi
}

package_audit_after() {
    local audit=$1 dir=${2:-"$1/archives"}
    package_check_archive_identity "$audit" "$dir" || return 1
    package_snapshot "$audit/after" || return 1
    package_marks "$audit/after" "$audit/after.marks" || return 1
    package_archives "$dir" "$audit/after.archives"
}

# Record exact installed package IDs from apt-mark; unqualified names must be unique.
package_marks() {
    local packages=$1 out=$2 mode name id candidate count version status
    local -A installed=() marks=()
    while IFS=$'\t' read -r id version status; do
        [[ $status == *' ok installed' ]] && installed[$id]=1
    done < "$packages"
    for mode in auto manual; do
        LC_ALL=C apt-mark "show$mode" > "$out.$mode" || return 1
        while IFS= read -r name; do
            if [[ $name == *:* ]]; then id=$name
            else
                count=0
                for candidate in "${!installed[@]}"; do
                    if [[ ${candidate%:*} == "$name" ]]; then id=$candidate; count=$((count+1)); fi
                done
                ((count == 1)) || { cleanup_error "Ambiguous mark: $name"; return 1; }
            fi
            [[ ${installed[$id]+present} && ! ${marks[$id]+present} ]] || {
                cleanup_error "Unexpected mark: $name"; return 1; }
            marks[$id]=$mode
        done < "$out.$mode"
    done
    [[ ${#marks[@]} == "${#installed[@]}" ]] || {
        cleanup_error 'Incomplete APT mark inventory'; return 1; }
    for id in "${!marks[@]}"; do printf '%s\t%s\n' "$id" "${marks[$id]}"; done |
        LC_ALL=C sort > "$out"
}

# Private cache only: preserve unknown changes by failing closed. The lock and
# partial directory are APT-created control entries, not archive payloads.
package_archives() {
    local dir=$1 out=$2 path name hash
    [[ -d $dir && ! -L $dir && $(realpath -e -- "$dir") == "$dir" ]] || return 1
    find -P "$dir" -mindepth 1 -maxdepth 1 -print0 > "$out.paths" || return 1
    : > "$out.unsorted" || return 1
    while IFS= read -r -d '' path; do
        name=${path##*/}
        case "$name" in
            lock) [[ -f $path && ! -L $path && ! -s $path ]] || return 1
                  printf 'lock\t%s\n' "$name" >> "$out.unsorted" || return 1 ;;
            partial) [[ -d $path && ! -L $path ]] || return 1
                     printf 'directory\t%s\n' "$name" >> "$out.unsorted" || return 1 ;;
            *.deb) [[ $name =~ ^[A-Za-z0-9.+_%:~-]+\.deb$ && -f $path && ! -L $path ]] || return 1
                   hash=$(sha256sum -- "$path") || return 1
                   printf '%s\t%s\n' "${hash%% *}" "$name" >> "$out.unsorted" || return 1 ;;
            *) cleanup_error "Unexplained private archive entry: $name"; return 1 ;;
        esac
    done < "$out.paths"
    LC_ALL=C sort "$out.unsorted" > "$out"
}

package_archive_cleanup() {
    local audit=$1 dir=$2 kind name
    package_check_archive_identity "$audit" "$dir" || return 1
    package_archives "$dir" "$audit/final.archives" || return 1
    cmp -s "$audit/after.archives" "$audit/final.archives" || {
        cleanup_error 'Private APT archive changed during cleanup'; return 1; }
    # Empty partial only; rmdir never deletes unknown descendants.
    if [[ -d $dir/partial ]]; then rmdir -- "$dir/partial" || return 1; fi
    while IFS=$'\t' read -r kind name; do
        [[ $kind == directory ]] && continue
        rm -- "$dir/$name" || return 1
    done < "$audit/final.archives"
    rmdir -- "$dir" || return 1
}

package_cleanup() {
    local audit=$1 lock=$2 dir=${3:-"$1/archives"} id version status extra name candidate count entry kind metadata
    local -A before=() after=() fresh=() planned=() remaining=() before_marks=() after_marks=() current_marks=() explicitly_requested=()
    local -a restore_auto=()
    local -a targets=()
    while IFS=$'\t' read -r id version status extra; do
        before[$id]="$version"$'\t'"$status"
    done < "$audit/before" || return 1
    while IFS=$'\t' read -r id version status extra; do
        after[$id]="$version"$'\t'"$status"
        if [[ ! ${before[$id]+present} ]]; then
            [[ $status == 'install ok installed' ]] ||
                { cleanup_error "Unexpected new package state: $id"; return 1; }
            fresh[$id]=$version
            targets+=("$id")
        fi
    done < "$audit/after" || return 1
    for id in "${!before[@]}"; do
        [[ ${after[$id]-} == "${before[$id]}" ]] ||
            { cleanup_error "Preexisting record changed: $id"; return 1; }
    done
    printf '%s\n' "${targets[@]}" > "$audit/targets.txt" || return 1
    package_snapshot "$audit/current" || return 1
    cmp -s "$audit/after" "$audit/current" ||
        { cleanup_error 'Package snapshot changed after installation'; return 1; }
    package_marks "$audit/current" "$audit/current.marks" || return 1
    cmp -s "$audit/current.marks" "$audit/after.marks" || { cleanup_error 'APT marks changed after installation'; return 1; }
    package_check_archive_identity "$audit" "$dir" || return 1
    package_archives "$dir" "$audit/current.archives" || return 1
    cmp -s "$audit/current.archives" "$audit/after.archives" || { cleanup_error 'Private cache changed after installation'; return 1; }
    # Every retained archive must describe a package newly installed by this run.
    # A validly named foreign .deb is not sufficient attribution.
    while IFS=$'\t' read -r kind name; do
        [[ $name == *.deb ]] || continue
        metadata=$(LC_ALL=C dpkg-deb --show --showformat='${Package}\t${Architecture}\t${Version}\n' "$dir/$name") || return 1
        IFS=$'\t' read -r candidate entry version extra <<< "$metadata"
        id="$candidate:$entry"
        [[ -n $candidate && -n $entry && -n $version && -z $extra && ${fresh[$id]-} == "$version" ]] || {
            cleanup_error "Unattributed APT archive: $name"; return 1; }
    done < "$audit/current.archives"
    while IFS=$'\t' read -r id status; do before_marks[$id]=$status; done < "$audit/before.marks"
    while IFS=$'\t' read -r id status; do after_marks[$id]=$status; done < "$audit/after.marks"
    # Only the exact lock requests could legitimately promote existing marks.
    # Download tools are installed only when absent, so cannot promote one.
    while IFS= read -r entry || [[ -n $entry ]]; do
        [[ -z $entry || $entry == \#* ]] && continue
        [[ $entry == *=* ]] || return 1
        explicitly_requested[${entry%%=*}]=1
    done < "$lock" || return 1
    for id in "${!before_marks[@]}"; do
        if [[ ${before_marks[$id]} == auto && ${after_marks[$id]-} == manual ]]; then
            [[ ${explicitly_requested[$id]+present} || ${explicitly_requested[${id%:*}]+present} ]] || {
                cleanup_error "Unexplained APT mark promotion: $id"; return 1; }
            restore_auto+=("$id")
        elif [[ ${before_marks[$id]} != "${after_marks[$id]-}" ]]; then
            cleanup_error "Unexpected APT mark change: $id"; return 1
        fi
    done
    printf '%s\n' "${restore_auto[@]}" > "$audit/restore-auto.txt" || return 1
    if ((${#targets[@]})); then
    local -a opts=( -o APT::Get::AutomaticRemove=false -o APT::Get::Purge=true -o "Dir::Cache::archives=$dir" --no-install-recommends --no-upgrade )
    sudo env LC_ALL=C DEBIAN_FRONTEND=noninteractive apt-get -s "${opts[@]}" purge "${targets[@]}" > "$audit/simulation.log" 2>&1 || return 1
    local line summary=0
    # APT may print an unqualified name. Accept it only when unique.
    while IFS= read -r line; do
        case "$line" in
            Purg\ *)
                [[ $line =~ ^Purg\ ([a-z0-9][a-z0-9+.-]+(:[a-z0-9-]+)?)\ \[([^]]+)\]$ ]] ||
                    { cleanup_error "Ambiguous simulated removal: $line"; return 1; }
                name=${BASH_REMATCH[1]}; version=${BASH_REMATCH[3]}
                if [[ $name == *:* ]]; then id=$name
                else
                    count=0
                    for candidate in "${!after[@]}"; do
                        if [[ ${candidate%:*} == "$name" ]]; then id=$candidate; count=$((count+1)); fi
                    done
                    ((count == 1)) || { cleanup_error "Ambiguous package architecture: $name"; return 1; }
                fi
                [[ ${fresh[$id]-} == "$version" && ! ${planned[$id]+present} ]] ||
                    { cleanup_error "Unapproved simulated removal: $id"; return 1; }
                planned[$id]=1 ;;
            Inst\ *|Conf\ *|Remv\ *) cleanup_error "Unexpected simulated change: $line"; return 1 ;;
            *' upgraded, '*' newly installed, '*' to remove and '*' not upgraded.'*)
                [[ $line =~ ^0\ upgraded,\ 0\ newly\ installed,\ ([0-9]+)\ to\ remove\ and\ [0-9]+\ not\ upgraded\.$ &&
                   ${BASH_REMATCH[1]} == "${#targets[@]}" ]] ||
                    { cleanup_error "Unexpected simulated summary: $line"; return 1; }
                summary=$((summary+1)) ;;
            *)
                if [[ $line =~ ^[[:space:]]*(Remv|Inst|Conf|Purg)([[:space:]]|$) ]]; then
                    cleanup_error "Ambiguous simulated operation: $line"; return 1
                fi ;;
        esac
    done < "$audit/simulation.log" || return 1
    [[ $summary == 1 && ${#planned[@]} == "${#targets[@]}" ]] ||
        { cleanup_error 'Incomplete simulation'; return 1; }
    package_snapshot "$audit/pre-remove" || return 1
    cmp -s "$audit/after" "$audit/pre-remove" ||
        { cleanup_error 'Package state changed during simulation'; return 1; }
    package_marks "$audit/pre-remove" "$audit/pre-remove.marks" || return 1
    cmp -s "$audit/after.marks" "$audit/pre-remove.marks" || return 1
    package_check_archive_identity "$audit" "$dir" || return 1
    package_archives "$dir" "$audit/pre-remove.archives" || return 1
    cmp -s "$audit/after.archives" "$audit/pre-remove.archives" || return 1
    sudo env LC_ALL=C DEBIAN_FRONTEND=noninteractive apt-get -y "${opts[@]}" purge "${targets[@]}" > "$audit/removal.log" 2>&1 || return 1
    fi
    package_snapshot "$audit/final" || return 1
    while IFS=$'\t' read -r id version status extra; do
        remaining[$id]="$version"$'\t'"$status"
        if [[ ! ${before[$id]+present} ]]; then
            cleanup_error "Unexpected remaining record: $id"; return 1
        fi
    done < "$audit/final" || return 1
    for id in "${!before[@]}"; do
        [[ ${remaining[$id]-} == "${before[$id]}" ]] ||
            { cleanup_error "Unexpected change after removal: $id"; return 1; }
    done
    package_marks "$audit/final" "$audit/post-purge.marks" || return 1
    while IFS=$'\t' read -r id status; do current_marks[$id]=$status; done < "$audit/post-purge.marks"
    for id in "${!before_marks[@]}"; do
        [[ ${current_marks[$id]-} == "${after_marks[$id]-}" ]] || {
            cleanup_error "Unexpected mark after purge: $id"; return 1; }
    done
    if ((${#restore_auto[@]})); then
        package_snapshot "$audit/pre-mark" || return 1
        cmp -s "$audit/final" "$audit/pre-mark" || return 1
        package_marks "$audit/pre-mark" "$audit/pre-mark.marks" || return 1
        cmp -s "$audit/post-purge.marks" "$audit/pre-mark.marks" || return 1
        sudo env LC_ALL=C apt-mark auto "${restore_auto[@]}" > "$audit/mark-restore.log" 2>&1 || return 1
    fi
    package_marks "$audit/final" "$audit/final.marks" || return 1
    cmp -s "$audit/final.marks" "$audit/before.marks" || { cleanup_error 'APT mark restoration incomplete'; return 1; }
    package_snapshot "$audit/final-verified" || return 1
    cmp -s "$audit/before" "$audit/final-verified" || return 1
    package_archive_cleanup "$audit" "$dir" || return 1
}

# The PTY profile is deliberately limited to the inventory exercised in stage 2.
# Reject an unexpected layout before moving documents or removing the console helper.
# Drivers invoke this only after creating a fresh install and verifying MC.
cleanup_pty_install() {
    local work=$1 src=$2 root=$3 linkage=$4
    local install="$1/install" docs="$1/documentation" rel path item name source target
    local -a dirs=(share/man share/man/man1 share/man/ru share/man/ru/man1)
    local -a pages=(share/man/man1/mc.1 share/man/man1/mcedit.1 share/man/man1/mcview.1 share/man/ru/man1/mc.1)
    local -A known=()
    local -a license_sources=() license_targets=()

    for path in "$work" "$install" "$install/share" "$install/libexec" "$install/libexec/mc"; do
        [[ -d $path && ! -L $path && $(realpath -e -- "$path") == "$path" ]] ||
            { cleanup_error "Unexpected PTY directory: $path"; return 1; }
    done
    for rel in "${dirs[@]}"; do
        path="$install/$rel"
        [[ -d $path && ! -L $path && $(realpath -e -- "$path") == "$path" ]] ||
            { cleanup_error "Unexpected man directory: $rel"; return 1; }
        known[$path]=1
    done
    for rel in "${pages[@]}" libexec/mc/cons.saver; do
        path="$install/$rel"
        [[ -f $path && ! -L $path && $(realpath -e -- "$path") == "$path" ]] ||
            { cleanup_error "Unexpected PTY file: $rel"; return 1; }
        known[$path]=1
    done
    find -P "$install/share/man" -print0 > "$work/logs/pty-man-paths.nul" || return 1
    while IFS= read -r -d '' path; do
        [[ ${known[$path]+present} ]] ||
            { cleanup_error "Unknown man entry: $path"; return 1; }
    done < "$work/logs/pty-man-paths.nul"

    # Documentation must be new. Preserve source notices before cleaning source copies.
    [[ ! -e $docs && ! -L $docs ]] ||
        { cleanup_error "Documentation directory already exists: $docs"; return 1; }
    for name in COPYING README AUTHORS; do
        license_sources+=("$src/$name"); license_targets+=("mc/$name")
    done
    for name in README.md LGPL-2.0.txt LGPL-2.1.txt; do
        license_sources+=("$root/licenses/$name"); license_targets+=("delivery/licenses/$name")
    done
    license_sources+=("$root/LICENSE"); license_targets+=("delivery/LICENSE")
    if [[ $linkage == static ]]; then
        for name in COPYING COPYING.LIB; do
            license_sources+=("$work/libiconv-source/libiconv-1.18/$name"); license_targets+=("libiconv/$name")
        done
    fi
    for path in "${license_sources[@]}"; do
        [[ -f $path && ! -L $path && $(realpath -e -- "$path") == "$path" ]] ||
            { cleanup_error "Missing or unexpected license material: $path"; return 1; }
    done
    mkdir -- "$docs" || return 1
    mkdir -p -- "$docs/licenses/mc" "$docs/licenses/delivery/licenses" || return 1
    if [[ $linkage == static ]]; then mkdir -- "$docs/licenses/libiconv" || return 1; fi
    for item in "${!license_sources[@]}"; do
        source="${license_sources[$item]}"
        target="$docs/licenses/${license_targets[$item]}"
        cp -p -- "$source" "$target" || return 1
        cmp -- "$source" "$target" || return 1
        sha256sum -- "$target" || return 1
    done
    for rel in "${pages[@]}"; do sha256sum -- "$install/$rel" || return 1; done
    # Same work directory; move the validated tree intact, without following links.
    mv -T --no-copy -- "$install/share/man" "$docs/man" || return 1
    for rel in "${pages[@]}"; do sha256sum -- "$docs/${rel#share/}" || return 1; done
    sha256sum -- "$install/libexec/mc/cons.saver" || return 1
    rm -- "$install/libexec/mc/cons.saver" || return 1
}
