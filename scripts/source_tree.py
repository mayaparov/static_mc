#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify the complete vendored MC file set and copy it to a fresh build tree."""
import argparse
import hashlib
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def verify(root=ROOT):
    source = root / 'vendor/mc'
    expected = {}
    for line in (root / 'checksums/mc-files.sha256').read_text().splitlines():
        digest, name = line.split('  ', 1)
        expected[name] = digest
    actual = {}
    for path in source.rglob('*'):
        if path.is_symlink():
            raise ValueError(f'Symlink in source tree: {path}')
        if path.is_file():
            actual[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    if not expected or actual != expected:
        raise ValueError('Vendored source file set or SHA256 mismatch')
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'copy'])
    parser.add_argument('destination', nargs='?', type=Path)
    args = parser.parse_args()
    if (args.action == 'copy') != (args.destination is not None):
        parser.error('copy requires a new destination; check takes no destination')
    source = verify()
    if args.action == 'copy':
        shutil.copytree(source, args.destination)
        # Git retains execute bits, not timestamps. Avoid regenerating the old
        # autotools files solely because checkout gave inputs newer mtimes.
        import os
        for path in args.destination.rglob('*'):
            if path.is_file():
                os.utime(path, (0, 0))
    print('PASS: vendored MC source manifest')


if __name__ == '__main__':
    main()