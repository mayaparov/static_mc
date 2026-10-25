#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""UTF16 dialog search/replace use text strings, not NUL-containing wire bytes."""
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
    rows = []
    for encoding, key in [('utf-16-be', 'd'), ('utf-16-le', 'e'), ('utf-8', 'c')]:
        for operation in ['search', 'replace']:
            directory = args.output.resolve() / (encoding+'-'+operation)
            directory.mkdir()
            file = directory / 'input.txt'
            source = 'АёЯ FIND\nEND\n'
            file.write_bytes(source.encode(encoding))
            session = Session(args.binary.resolve(), directory, file)
            try:
                session.charset(key)
                if operation == 'search':
                    session.send(b'\x1b[18~')
                    session.send('ёЯ'.encode())
                    session.send(b'\r')
                    session.snap('found')
                    position = (session.screen.cursor.x, session.screen.cursor.y) == (1, 1)
                    expected = source
                else:
                    session.send(b'\x1bOS')
                    session.snap('replace-dialog')
                    session.send(b'FIND\t')
                    session.send('Ёж'.encode())
                    session.snap('configured')
                    session.send(b'\r')
                    session.snap('confirm')
                    session.send(b'\r')
                    session.snap('replaced')
                    position = True
                    expected = source.replace('FIND', 'Ёж')
                session.save()
            finally:
                clean = session.close()
            data = file.read_bytes()
            bom = {'utf-16-be': b'\xfe\xff', 'utf-16-le': b'\xff\xfe'}.get(encoding)
            if bom and data.startswith(bom):
                data = data[2:]
            row = dict(case=directory.name, position=position,
                       exact=data == expected.encode(encoding), clean_exit=clean)
            row['passed'] = position and row['exact'] and clean
            rows.append(row)
            print(json.dumps(row), flush=True)
    (args.output / 'results.json').write_text(json.dumps(rows, indent=2)+'\n')
    return int(not all(row['passed'] for row in rows))


if __name__ == '__main__':
    raise SystemExit(main())