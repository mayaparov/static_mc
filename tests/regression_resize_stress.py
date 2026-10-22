#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Installed MC resize/exit/byte regression, direct PTY or real SSH PTY.

No synthetic redraw keys. Raw protocol evidence is not human visual acceptance.
The optional SSH JSON is an argv ending in user@host with strict host-key options.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import select
import shlex
import signal
import struct
import subprocess
import termios
import time


def case(args, mode, modified):
    tag = mode + ('-modified' if modified else '')
    output = args.output / tag
    output.mkdir()
    remote = str(args.runtime_root / tag)
    ssh = json.loads(args.ssh_json.read_text()) if args.ssh_json else None
    run = lambda command: subprocess.run((ssh + [command]) if ssh else ['/bin/bash', '-c', command],
                                         capture_output=True, check=True)
    prepare = (f'mkdir -p {shlex.quote(remote)}/home/.mc-4.6.4; '
               f'printf "[Misc]\\ndisplay_codepage=UTF-8\\n" >{remote}/home/.mc-4.6.4/ini; '
               f'printf "Я\\n" >{remote}/input.txt')
    # Refuse to overwrite a previous runtime directory, including remote runs.
    run(f'test ! -e {shlex.quote(remote)} && {prepare}')
    identity = run('sha256sum ' + shlex.quote(str(args.binary))).stdout.decode().strip()
    target = remote if mode == 'panels' else remote + '/input.txt'
    mc = [str(args.binary), '-u', '-d'] + ([] if mode == 'panels' else ['-e']) + [target]
    command = (f'cd {remote}; env HOME={remote}/home LC_ALL=C.UTF-8 TERM=xterm '
               + shlex.join(mc) + '; rc=$?; printf "\\nMC_EXIT=%s\\n" "$rc"; stty -a; exit "$rc"')
    argv = ssh[:-1] + ['-tt', ssh[-1], command] if ssh else ['/bin/bash', '-c', command]
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 120, 0, 0))

    def setup():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    process = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave,
                                env={**os.environ, 'TERM': 'xterm'}, preexec_fn=setup)
    os.close(slave)
    raw = bytearray()

    def drain(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if select.select([master], [], [], 0.03)[0]:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    return
                if not data:
                    return
                raw.extend(data)

    def send(data):
        os.write(master, data)
        drain(.25)

    steps = []
    forced = False
    try:
        drain(1.5)
        if modified:
            send(b'X')
        if mode == 'dialog':
            send(b'\x1b[18~')
        for cycle in range(args.cycles):
            for rows, cols in [(12, 40), (45, 160), (30, 120)]:
                n = len(raw)
                fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
                drain(args.delay)
                steps.append(dict(cycle=cycle, rows=rows, columns=cols, bytes=len(raw)-n,
                                  process_exit=process.poll()))
                if process.poll() is not None:
                    break
            if process.poll() is not None:
                break
        if mode == 'dialog':
            send(b'\x1b\x1b')
        if modified:
            send(b'\x1bOQ')
            if b'Confirm save file?' in raw[-5000:]:
                send(b'\r')
        send(b'\x1b[21~')
        if mode == 'panels' and b'Do you really want to quit' in raw[-5000:]:
            send(b'\r')
        drain(.5)
        try:
            status = process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            forced = True
            os.killpg(process.pid, signal.SIGTERM)
            status = process.wait(timeout=5)
        tty = termios.tcgetattr(master)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        os.close(master)
        (output / 'terminal.raw').write_bytes(raw)
    actual = run('cat ' + shlex.quote(remote+'/input.txt')).stdout
    (output/'saved.bin').write_bytes(actual)
    expected = ('XЯ\n' if modified else 'Я\n').encode()
    diagnostic = any(x in raw for x in [b'corrupted', b'AddressSanitizer', b'unaligned tcache', b'Segmentation fault', b'Aborted'])
    result = dict(case=tag, binary=identity, argv=argv, cycles=args.cycles, delay=args.delay,
                  ssh=bool(ssh), status=status, forced=forced, steps=steps,
                  exact_bytes=actual == expected, sha256=hashlib.sha256(actual).hexdigest(),
                  alternate_exit=b'\x1b[?1049l' in raw,
                  terminal_restored=(b' isig icanon ' in raw or b' icanon ' in raw) and b' echo ' in raw,
                  local_terminal_restored=bool(tty[3]&termios.ICANON) and bool(tty[3]&termios.ECHO),
                  summary=b'MC_EXIT=0' in raw, heap_diagnostic=diagnostic)
    result['passed'] = (status == 0 and not forced and not diagnostic and result['summary']
                        and result['exact_bytes'] and result['alternate_exit']
                        and result['terminal_restored'] and result['local_terminal_restored']
                        and len(steps) == args.cycles*3 and all(x['bytes'] > 0 for x in steps))
    (output/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ['steps', 'argv']}), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--runtime-root', type=Path, required=True)
    parser.add_argument('--ssh-json', type=Path)
    parser.add_argument('--cycles', type=int, default=10)
    parser.add_argument('--delay', type=float, default=.3)
    args = parser.parse_args()
    if args.cycles < 1 or args.delay <= 0 or not args.runtime_root.is_absolute():
        parser.error('Positive cycles/delay and absolute runtime-root are required')
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    results = [case(args, mode, modified) for mode, modified in
               [('editor', False), ('editor', True), ('panels', False), ('dialog', False)]]
    (args.output/'results.json').write_text(json.dumps(results, indent=2)+'\n')
    raise SystemExit(not all(r['passed'] for r in results))


if __name__ == '__main__':
    main()