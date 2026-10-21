#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Measure idle PTY resize output; never send a key to provoke redraw."""
import argparse
import fcntl
import json
from pathlib import Path
import struct
import termios

from regression_input import Session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for mode in ['editor', 'panels', 'dialog']:
        directory = args.output.resolve() / mode
        directory.mkdir()
        file = directory / 'input.txt'
        file.write_text('Я ё ASCII\n')
        if mode == 'panels':
            file = directory
        session = Session(args.binary.resolve(), directory, file,
                          mode='-e' if mode != 'panels' else '')
        if mode == 'dialog':
            session.send(b'\x1b[18~')
        steps = []
        for rows, cols in [(12, 40), (45, 160), (30, 120)]:
            session.screen.resize(lines=rows, columns=cols)
            before = len(session.raw)
            fcntl.ioctl(session.master, termios.TIOCSWINSZ,
                        struct.pack('HHHH', rows, cols, 0, 0))
            session.drain(0.9)
            text = session.snap(f'{cols}x{rows}')
            steps.append(dict(rows=rows, columns=cols,
                              output_bytes=len(session.raw)-before,
                              last_row=text.splitlines()[-1]))
        if mode == 'dialog':
            session.send(b'\x1b\x1b')
        session.close()
        result = dict(case=mode, steps=steps,
                      passed=all(step['output_bytes'] > 0 for step in steps),
                      note='Output presence is necessary, not sufficient visual correctness')
        results.append(result)
        print(json.dumps(result), flush=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2)+'\n')
    raise SystemExit(not all(r['passed'] for r in results))


if __name__ == '__main__':
    main()