#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Safely unpack the checksum-pinned nested source archive, or snapshot files."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile


def extract(archive, destination):
    # Python's data filter rejects escapes and unsafe special files. This archive
    # contains only regular files/directories; reject links as an extra safeguard.
    with tarfile.open(archive, 'r:gz') as stream:
        members = stream.getmembers()
        if sum(m.size for m in members) > 100 * 1024 * 1024:
            raise ValueError('Unexpected unpacked archive size')
        if any(not (m.isfile() or m.isdir()) for m in members):
            raise ValueError('Links and special files are not accepted')
        stream.extractall(destination, members=members, filter='data')


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--snapshot':
        root = Path(sys.argv[2])
        print(json.dumps({str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest()
                          for f in sorted(root.rglob('*')) if f.is_file()}, indent=2))
    elif len(sys.argv) == 3:
        archive, destination = map(Path, sys.argv[1:])
        if any(destination.iterdir()):
            raise ValueError('Extraction destination must be empty')
        extract(archive, destination)
        extract(destination / 'mc-4.6.4-utf16-1.tar.gz', destination)
        if not (destination / 'mc-4.6.4-utf16-1/configure').is_file():
            raise ValueError('Expected configure not found')
    else:
        raise SystemExit('Usage: source_archive.py ARCHIVE EMPTY_DIR | --snapshot SOURCE_DIR')


if __name__ == '__main__':
    main()