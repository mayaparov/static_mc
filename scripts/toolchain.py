#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Install or verify exact Debian build package versions; never silently upgrade."""
import argparse
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def load_lock(path):
    entries = []
    for line in path.read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        if not re.fullmatch(r'[a-z0-9][a-z0-9+.:\-]*=[A-Za-z0-9.+:~\-]+', line):
            raise ValueError(f'Invalid lock entry: {line}')
        entries.append(tuple(line.split('=', 1)))
    if not entries or len({name for name, _ in entries}) != len(entries):
        raise ValueError('Empty lock or duplicate package')
    return entries


def check(entries):
    errors = []
    for name, expected in entries:
        result = subprocess.run(['dpkg-query', '-W', '-f=${Status}\t${Version}', name],
                                capture_output=True, text=True)
        actual = result.stdout.strip()
        if result.returncode or actual != 'install ok installed\t' + expected:
            errors.append(f'{name}: expected {expected}; found {actual or "not installed"}')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'install'])
    args = parser.parse_args()
    entries = load_lock(ROOT / 'toolchain/debian13-amd64.lock')
    if args.action == 'install':
        subprocess.run(['sudo', 'apt-get', 'update'], check=True)
        # No --allow-downgrades, no repository rewrites, no fallback versions.
        subprocess.run(['sudo', 'env', 'DEBIAN_FRONTEND=noninteractive', 'apt-get',
                        'install', '-y', '--no-install-recommends',
                        *[f'{name}={version}' for name, version in entries]], check=True)
    errors = check(entries)
    if errors:
        raise SystemExit('Toolchain lock mismatch:\n' + '\n'.join(errors) +
                         '\nUse the documented Debian environment; do not rewrite the lock to bypass this check.')
    print(f'PASS: {len(entries)} exact Debian package versions')


if __name__ == '__main__':
    main()