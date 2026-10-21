#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Legacy editor line/glyph and exact-byte checks on installed MC."""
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
    upper = 'АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
    results = []
    for encoding, key in [('koi8-r', 'a'), ('koi8-u', 'b'), ('cp866', '9'),
                          ('iso8859-5', '3'), ('cp1251', '5')]:
        for tag, text in [('single', 'ё\n'), ('minimum', 'А\nё\n'),
                          ('alphabet', upper+'\n'+upper.lower()+'\n'),
                          ('no-final-lf', 'А\nё')]:
            directory = args.output.resolve() / (encoding+'-'+tag)
            directory.mkdir()
            file = directory / 'input.txt'
            original = text.encode(encoding)
            file.write_bytes(original)
            session = Session(args.binary.resolve(), directory, file)
            session.charset(key)
            screen = session.snap('loaded').splitlines()[1:]
            displayed = all(screen[i].rstrip() == line for i, line in enumerate(text.splitlines()))
            session.save()
            unchanged = file.read_bytes() == original
            # One Down must reach the second line, not a swallowed LF.
            session.send(b'\x1b[B' if '\n' in text.rstrip('\n') else b'\x1b[H')
            session.send(b'\x1b[H')
            session.send(b'X')
            session.save()
            lines = text.splitlines(keepends=True)
            index = 1 if len(lines) > 1 else 0
            lines[index] = 'X' + lines[index]
            expected = ''.join(lines).encode(encoding)
            edited = file.read_bytes() == expected
            clean = session.close()
            result = dict(case=directory.name, displayed=displayed, unchanged=unchanged,
                          edit_bytes=edited, clean_exit=clean,
                          passed=displayed and unchanged and edited and clean)
            results.append(result)
            print(json.dumps(result), flush=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2)+'\n')
    raise SystemExit(not all(r['passed'] for r in results))


if __name__ == '__main__':
    main()