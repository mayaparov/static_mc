#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Direct/shell isolated PTY: Ctrl+C vs SIGINT, idle/dialog/modified."""
import argparse
import json
import os
from pathlib import Path
import signal
import termios

from regression_input import Session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for shell in [False, True]:
        for method in ['key', 'signal']:
            for state in ['idle', 'dialog', 'modified']:
                directory = args.output.resolve() / f'{shell}-{method}-{state}'
                directory.mkdir()
                file = directory / 'input.txt'
                file.write_text('Я\n')
                session = Session(args.binary.resolve(), directory, file, shell=shell)
                if state == 'dialog':
                    session.send(b'\x1b[18~')
                if state == 'modified':
                    session.send(b'X')
                initial = termios.tcgetattr(session.master)
                foreground = os.tcgetpgrp(session.master)
                if method == 'key':
                    session.send(b'\x03')
                else:
                    os.killpg(foreground, signal.SIGINT)
                    session.drain(0.2)
                session.drain(0.3)
                screen = session.snap('after-interrupt')
                status = session.process.poll()
                alive = status is None
                if state == 'dialog' and alive:
                    session.send(b'\x1b\x1b')
                if state == 'modified' and alive:
                    # SIGINT must not silently discard the modified buffer.
                    session.send(b'\x1b\x1b')
                    session.save()
                clean = session.close()
                restored = json.loads((directory/'terminal-exit.json').read_text())
                raw = (directory / 'terminal.raw').read_bytes()
                expected = ('XЯ\n' if state == 'modified' else 'Я\n').encode()
                result = dict(case=directory.name, initial_isig=bool(initial[3]&termios.ISIG),
                              foreground=foreground, exit_after_interrupt=status,
                              alive_after_interrupt=alive, clean_exit=clean,
                              alternate_exit=b'\x1b[?1049l' in raw,
                              terminal_restored=restored['canonical'] and restored['echo'],
                              exact_bytes=file.read_bytes() == expected,
                              modified_prompt=('Save' in screen or 'save' in screen))
                result['passed'] = (clean and result['alternate_exit'] and result['terminal_restored'] and result['exact_bytes']
                                    and (state != 'modified' or alive))
                results.append(result)
                print(json.dumps(result), flush=True)
    (args.output/'results.json').write_text(json.dumps(results, indent=2)+'\n')
    raise SystemExit(not all(r['passed'] for r in results))


if __name__ == '__main__':
    main()