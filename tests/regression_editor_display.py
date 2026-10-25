#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Configured single-byte editor display must not depend on effective locale."""
import argparse
import json
from pathlib import Path

from regression_input import Session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    # Non-UTF8 display defaults the source to that codepage: explicitly select UTF8.
    for encoding, key in [('utf-8', 'c'), ('cp1251', '5'), ('cp866', '9'), ('koi8-r', 'a')]:
        for display in ['CP1251', 'KOI8-R']:
            directory = args.output.resolve() / (encoding+'-'+display)
            directory.mkdir()
            file = directory / 'input.txt'
            data = 'АёЯ\n'.encode(encoding)
            file.write_bytes(data)
            session = Session(args.binary.resolve(), directory, file,
                              display=display, locale='ru_RU.CP1251')
            session.charset(key)
            visible = 'АёЯ' in session.snap('selected')
            session.save()
            clean = session.close()
            row = dict(case=directory.name, visible=visible,
                       exact=file.read_bytes() == data, clean_exit=clean)
            row['passed'] = visible and row['exact'] and clean
            results.append(row)
            print(json.dumps(row), flush=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2)+'\n')
    return int(not all(row['passed'] for row in results))


if __name__ == '__main__':
    raise SystemExit(main())