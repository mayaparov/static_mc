#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""PTY UTF-8 smoke, optionally in bubblewrap without system shared libraries."""
import argparse
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import termios
import time

import pyte

FIXTURES = Path(__file__).resolve().parent / 'fixtures'


def run_case(binary, output, mode, isolated):
    directory = output / (('isolated-' if isolated else 'host-') + mode)
    directory.mkdir()
    home = directory / 'home'
    settings = home / '.mc-4.6.4'
    settings.mkdir(parents=True)
    (settings / 'bindings').write_text('default/*\n\tView=\n')
    text = (FIXTURES / 'input.txt').read_bytes()
    expected = (FIXTURES / 'expected-edit.txt').read_bytes()
    added = expected[:-len(text)]
    (directory / 'input.txt').write_bytes(text)
    (directory / 'edit.txt').write_bytes(text)
    env = {'HOME': str(home), 'TERM': 'xterm', 'LANG': 'C.UTF-8',
           'LC_ALL': 'C.UTF-8', 'PATH': '/usr/bin:/bin', 'SHELL': '/bin/sh',
           'USER': 'proof', 'LOGNAME': 'proof'}
    command = [str(binary), '-u', '-d', '-e' if mode == 'editor' else '-v',
               str(directory / ('edit.txt' if mode == 'editor' else 'input.txt'))]
    if isolated:
        (directory / 'passwd').write_text(f'proof:x:{os.getuid()}:{os.getgid()}:Proof:{home}:/bin/sh\n')
        (directory / 'group').write_text(f'proof:x:{os.getgid()}:\n')
        (directory / 'nsswitch.conf').write_text('passwd: files\ngroup: files\nhosts: files\n')
        prefix = binary.parent.parent
        wrapper = ['bwrap', '--die-with-parent', '--unshare-all', '--new-session',
                   '--ro-bind', str(prefix), str(prefix), '--proc', '/proc',
                   '--dev', '/dev', '--tmpfs', '/tmp', '--bind', str(directory), str(directory),
                   '--dir', '/etc', '--dir', '/usr/lib/locale', '--dir', '/usr/share',
                   '--ro-bind', '/usr/lib/locale/C.utf8', '/usr/lib/locale/C.utf8',
                   '--ro-bind', '/usr/share/terminfo', '/usr/share/terminfo']
        for name in ['passwd', 'group', 'nsswitch.conf']:
            wrapper += ['--ro-bind', str(directory / name), '/etc/' + name]
        wrapper += ['--chdir', str(directory), '--clearenv']
        for key, value in env.items():
            wrapper += ['--setenv', key, value]
        command = wrapper + ['--'] + command
    (directory / 'command.json').write_text(json.dumps({'argv': command, 'env': env}, indent=2))
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 120, 0, 0))

    def setup():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    process = subprocess.Popen(command, cwd=directory, env=env, stdin=slave,
                               stdout=slave, stderr=slave, preexec_fn=setup)
    os.close(slave)
    screen = pyte.Screen(120, 30)
    stream = pyte.ByteStream(screen)
    raw = bytearray()

    def drain(seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if select.select([master], [], [], 0.1)[0]:
                try:
                    data = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        return
                    raise
                if not data:
                    return
                raw.extend(data)
                stream.feed(data)

    def snap(label):
        value = '\n'.join(screen.display) + '\n'
        (directory / (label + '.txt')).write_text(value)
        return value

    def send(data):
        os.write(master, data)
        drain(1.2)

    forced = False
    typed_visible = False
    try:
        drain(3)
        visible = 'Привет, мир! Кириллица: ё Ё.' in snap('initial')
        if process.poll() is None:
            if mode == 'editor':
                send(added.replace(b'\n', b'\r'))
                typed_visible = added.decode().strip() in snap('typed')
                send(b'\x1bOQ')
                if 'Confirm save file?' in '\n'.join(screen.display):
                    send(b'\r')
                snap('saved')
            send(b'\x1b[21~')
            drain(1)
        # PTY may close before bwrap's monitor has reaped its child. EIO from
        # drain is not proof that the wrapper has already exited.
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            forced = True
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        try:
            code = process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            code = process.wait()
        os.close(master)
        (directory / 'terminal.raw').write_bytes(raw)
    exact = (directory / 'edit.txt').read_bytes() == expected
    passed = code == 0 and not forced and visible
    if mode == 'editor':
        passed = passed and typed_visible and exact
    return {'case': directory.name, 'exit_code': code, 'forced': forced,
            'text_visible': visible, 'typed_visible': typed_visible,
            'exact_save': exact, 'passed': passed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path, help='New output directory')
    parser.add_argument('--isolated', action='store_true', help='Also run bubblewrap scenarios')
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    if binary.parent.name != 'bin':
        parser.error('Expected full installed prefix with bin/mc, not a detached binary')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    results = []
    for isolated in ([False, True] if args.isolated else [False]):
        for mode in ['viewer', 'editor']:
            result = run_case(binary, output, mode, isolated)
            results.append(result)
            print(json.dumps(result), flush=True)
    (output / 'results.json').write_text(json.dumps(results, indent=2) + '\n')
    raise SystemExit(0 if all(r['passed'] for r in results) else 1)


if __name__ == '__main__':
    main()