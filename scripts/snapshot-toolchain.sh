#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Called by toolchain.sh after explicit opt-in and lock parsing.
snapshot_install() (
    set -Eeuo pipefail
    source /etc/os-release
    [[ ${ID:-} == debian && ${VERSION_ID:-} == 13 ]] || { echo 'Snapshot preparation requires Debian 13' >&2; exit 1; }
    [[ $(dpkg --print-architecture) == amd64 ]] || { echo 'Snapshot preparation requires amd64' >&2; exit 1; }
    [[ $EUID != 0 ]] || { echo 'Run as a normal user inside the disposable VM' >&2; exit 1; }
    command -v sudo >/dev/null
    [[ -r /usr/share/keyrings/debian-archive-keyring.gpg ]] || { echo 'Debian archive keyring is required' >&2; exit 1; }

    # APT_CONFIG is read before the default configuration directory.
    # Only the guest's installed dpkg status and shipped archive keyring are reused.
    local scratch
    scratch=$(mktemp -d /tmp/mc-snapshot-apt.XXXXXXXX)
    trap 'sudo rm -rf -- "$scratch"' EXIT
    chmod 0755 "$scratch"
    mkdir -p "$scratch"/{conf.d,sources.list.d,preferences.d,trusted.gpg.d,lists/partial,archives/partial,log}
    cp -- "$ROOT/toolchain/debian13-amd64-snapshot.sources" "$scratch/sources.list.d/snapshot.sources"
    touch "$scratch"/{apt.conf.empty,sources.list,preferences}
    cat > "$scratch/apt.conf" <<CONFIG
Dir::Etc "$scratch";
Dir::Etc::main "$scratch/apt.conf.empty";
Dir::Etc::parts "$scratch/conf.d";
Dir::Etc::sourcelist "$scratch/sources.list";
Dir::Etc::sourceparts "$scratch/sources.list.d";
Dir::Etc::preferences "$scratch/preferences";
Dir::Etc::preferencesparts "$scratch/preferences.d";
Dir::Etc::trusted "$scratch/trusted.gpg";
Dir::Etc::trustedparts "$scratch/trusted.gpg.d";
Dir::State "$scratch";
Dir::State::status "/var/lib/dpkg/status";
Dir::State::lists "$scratch/lists";
Dir::State::extended_states "$scratch/extended_states";
Dir::Cache "$scratch";
Dir::Cache::archives "$scratch/archives";
Dir::Log "$scratch/log";
APT::Architecture "amd64";
APT::Architectures { "amd64"; };
APT::Update::Error-Mode "any";
CONFIG
    snapshot_apt() {
        sudo env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C DEBIAN_FRONTEND=noninteractive \
            APT_CONFIG="$scratch/apt.conf" apt-get "$@"
    }
    snapshot_apt update
    snapshot_apt install -y --no-install-recommends "$@"
)

# Keep the public standalone entry identical to toolchain.sh's opt-in gate.
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    set -Eeuo pipefail
    ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
    exec bash "$ROOT/scripts/toolchain.sh" snapshot-install "$@"
fi
