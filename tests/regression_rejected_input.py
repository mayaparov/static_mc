#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Queued UTF8 input must not lose representable suffix on encoding rejection.

PTY injection regression, not a substitute for actual X clipboard qualification.
"""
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
    for encoding, key in [('cp1251', '5'), ('cp866', '9'), ('koi8-r', 'a'),
                          ('koi8-u', 'b'), ('iso8859-5', '3')]:
        for index, text in enumerate(['АёZ', 'А界ёZ', 'А界\nё界Z']):
            directory = args.output.resolve() / (encoding + '-' + str(index))
            directory.mkdir()
            file = directory / 'input.txt'
            original = 'Я\n'.encode(encoding)
            file.write_bytes(original)
            expected = text.replace('界', '').encode(encoding) + b'Q' + original
            session = Session(args.binary.resolve(), directory, file)
            session.charset(key)
            # Deliberately deliver the complete stream before processing a warning.
            session.send(text.encode())
            after = session.snap('after-queued-input')
            warning = 'INPUT REJECTED' in after
            session.send(b'Q')
            session.save()
            clean = session.close()
            actual = file.read_bytes()
            (directory / 'expected.bin').write_bytes(expected)
            (directory / 'saved.bin').write_bytes(actual)
            reopen = Session(args.binary.resolve(), directory, file)
            reopen.charset(key)
            reopen.save()
            clean = reopen.close('reopen') and clean
            row = dict(case=directory.name, exact=actual == expected,
                       warning_expected=warning == ('界' in text),
                       reopen_exact=file.read_bytes() == expected, clean_exit=clean)
            row['passed'] = all(row[k] for k in
                                ['exact', 'warning_expected', 'reopen_exact', 'clean_exit'])
            results.append(row)
            print(json.dumps(row), flush=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
    return int(not all(row['passed'] for row in results))


if __name__ == '__main__':
    raise SystemExit(main())