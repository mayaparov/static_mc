#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Ordinary UTF-8 viewer control against an installed MC in a disposable HOME."""
import argparse
import fcntl
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import tempfile
import termios
import time

TEXT = 'Привет, мир! Ёж\n'


def viewer(mc, timeout=15):
    mc = Path(mc).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='mc-view-ordinary-') as temp:
        root = Path(temp)
        fixture = root / 'fixture.txt'
        fixture.write_text(TEXT, encoding='utf-8')
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
        env = {'HOME': str(root), 'PATH': '/usr/bin:/bin', 'TERM': 'xterm',
               'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8'}
        process = subprocess.Popen([str(mc), '-u', '-d', '-v', str(fixture)],
                                   stdin=slave, stdout=slave, stderr=slave,
                                   cwd=root, env=env, start_new_session=True)
        os.close(slave)
        output = bytearray()
        deadline = time.monotonic() + timeout
        sent_quit = False
        try:
            while time.monotonic() < deadline and process.poll() is None:
                ready, _, _ = select.select([master], [], [], 0.2)
                if ready:
                    try:
                        output.extend(os.read(master, 65536))
                    except OSError:
                        break
                if TEXT.rstrip().encode('utf-8') in output and not sent_quit:
                    os.write(master, b'\x1b[21~')  # F10
                    sent_quit = True
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
                raise RuntimeError('viewer did not exit before timeout')
            if process.returncode != 0 or not sent_quit:
                raise RuntimeError(f'viewer output/exit check failed: {process.returncode}')
            if fixture.read_bytes() != TEXT.encode('utf-8'):
                raise RuntimeError('fixture bytes changed')
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=5)
            os.close(master)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mc', help='path to MC in its complete installed prefix')
    args = parser.parse_args()
    viewer(args.mc)
    print('ordinary UTF-8 viewer: PASS')


if __name__ == '__main__':
    main()
