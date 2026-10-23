#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Full installed editor malformed UTF8 save/edit/reopen controls in UTF8 locale.

Uses the repository PTY adapter; this does not certify raster glyphs or legacy
terminal locales. Outputs retain original, expected, saved, raw PTY and exits.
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
    fixtures = {
        'invalid-lead': b'A\xffZ\n',
        'bad-continuation': b'A\xe2XZ\n',
        'truncated': b'A\xf0\x9f',
        'nul': b'A\0Z\n',
        'scalars': 'A\u007f\u0080\u07ff\u0800\ud7ff\ue000\U0010ffffZ\n'.encode(),
    }
    results = []
    for name, original in fixtures.items():
        for edit in [False, True]:
            directory = args.output.resolve() / (name + '-' + str(int(edit)))
            directory.mkdir()
            file = directory / 'input.txt'
            file.write_bytes(original)
            (directory / 'original.bin').write_bytes(original)
            expected = (b'X' if edit else b'') + original
            (directory / 'expected.bin').write_bytes(expected)
            exits = []
            for stage in ['save', 'reopen']:
                session = Session(args.binary.resolve(), directory, file)
                # Top alone may retain EOF column in a one-line no-LF file.
                session.charset('c')
                session.snap(stage + '-loaded')
                if stage == 'save' and edit:
                    session.send(b'X')
                session.save()
                exits.append(session.close(stage))
                (directory / (stage + '.bin')).write_bytes(file.read_bytes())
            result = dict(case=directory.name, exact=file.read_bytes() == expected,
                          clean_exit=all(exits))
            result['passed'] = result['exact'] and result['clean_exit']
            results.append(result)
            print(json.dumps(result), flush=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
    return int(not all(row['passed'] for row in results))


if __name__ == '__main__':
    raise SystemExit(main())