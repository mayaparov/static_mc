#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Real installed MC input/save/reopen regression (pyte is not visual acceptance)."""
import argparse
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


class Session:
    def __init__(self, binary, directory, file, mode='-e', shell=False,
                 display='UTF-8', locale='C.UTF-8'):
        self.directory = directory
        home = directory / 'home'
        settings = home / '.mc-4.6.4'
        settings.mkdir(parents=True, exist_ok=True)
        (settings / 'ini').write_text('[Misc]\ndisplay_codepage='+display+'\n')
        (settings / 'bindings').write_text('default/*\n\tView=\n')
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 30, 120, 0, 0))

        def setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        env = dict(HOME=str(home), TERM='xterm', LANG=locale, LC_ALL=locale,
                   PATH='/usr/bin:/bin', SHELL='/bin/sh', USER='builder', LOGNAME='builder')
        args = [str(binary), '-u', '-d'] + ([mode] if mode else []) + [str(file)]
        if shell:
            args = ['/bin/bash', '-c', '"$@"; rc=$?; printf "MC_STATUS=%s\\n" "$rc"; exit "$rc"', 'mc-shell', *args]
        self.process = subprocess.Popen(args, stdin=slave, stdout=slave, stderr=slave,
                                        cwd=directory, env=env, preexec_fn=setup)
        os.close(slave)
        self.screen = pyte.Screen(120, 30)
        self.stream = pyte.ByteStream(self.screen)
        if display != 'UTF-8':
            import codecs
            self.stream = pyte.Stream(self.screen)
            self.decoder = codecs.getincrementaldecoder(display)('replace')
        self.raw = bytearray()
        self.drain(0.5)

    def drain(self, seconds=0.15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if select.select([self.master], [], [], min(0.05, max(0, deadline-time.monotonic())))[0]:
                try:
                    data = os.read(self.master, 65536)
                except OSError:
                    return
                if not data:
                    return
                self.raw.extend(data)
                self.stream.feed(self.decoder.decode(data) if hasattr(self, 'decoder') else data)

    def send(self, data):
        os.write(self.master, data)
        self.drain()

    def snap(self, name):
        text = '\n'.join(self.screen.display)
        (self.directory / (name + '.txt')).write_text(text)
        return text

    def charset(self, hotkey):
        if hotkey:
            self.send(b'\x14')
            self.snap('charset-menu')
            self.send(hotkey.encode())
        self.send(b'\x1b<')
        self.send(b'\x1b[H')

    def save(self):
        self.send(b'\x1bOQ')
        if 'Confirm save file?' in self.snap('save'):
            self.send(b'\r')

    def close(self, name='terminal'):
        self.send(b'\x1b[21~')
        self.drain(1.2)
        forced = False
        try:
            code = self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            forced = True
            os.killpg(self.process.pid, signal.SIGTERM)
            try:
                code = self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                code = self.process.wait()
        restored = termios.tcgetattr(self.master)
        os.close(self.master)
        (self.directory / (name + '.raw')).write_bytes(self.raw)
        (self.directory / (name + '-exit.json')).write_text(json.dumps(dict(
            code=code, forced=forced, canonical=bool(restored[3] & termios.ICANON),
            echo=bool(restored[3] & termios.ECHO))))
        return code == 0 and not forced


def run(binary, output, encoding, hotkey, bom, text, fragmented):
    name = f'{encoding}-bom{int(bom)}-{text}-{int(fragmented)}'
    directory = output / name
    directory.mkdir()
    file = directory / 'input.txt'
    marker = {'utf-16-le': b'\xff\xfe', 'utf-16-be': b'\xfe\xff'}.get(encoding, b'')
    file.write_bytes((marker if bom else b'') + 'Я\n'.encode(encoding))
    expected = marker + (text + 'Я\n').encode(encoding)
    session = Session(binary, directory, file)
    session.charset(hotkey)
    session.snap('loaded')
    if fragmented:
        for byte in text.encode():
            session.send(bytes([byte]))
    else:
        session.send(text.encode())
    visible = text + 'Я' in session.snap('typed')
    session.save()
    exited = session.close()
    saved = file.read_bytes()
    (directory / 'saved.bin').write_bytes(saved)
    reopen = Session(binary, directory, file)
    reopen.charset(hotkey)
    reopened = text + 'Я' in reopen.snap('reopened')
    # Charset selection rebuilds the buffer and marks it modified in this MC.
    reopen.save()
    exited = reopen.close('reopen') and exited
    return dict(case=name, visible=visible, exact_bytes=saved == expected,
                reopened=reopened, clean_exit=exited,
                passed=visible and saved == expected and reopened and exited)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for encoding, key in [('utf-16-le', 'e'), ('utf-16-be', 'd'), ('utf-8', ''), ('cp1251', '5')]:
        for bom in ([False, True] if encoding.startswith('utf-16') else [False]):
            for text in ['XY', 'Аё', 'XАё123', 'XАё']:
                for fragmented in [False, True]:
                    result = run(args.binary.resolve(), args.output.resolve(), encoding, key, bom, text, fragmented)
                    results.append(result)
                    print(json.dumps(result, ensure_ascii=False), flush=True)
    (args.output / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2)+'\n')
    raise SystemExit(not all(r['passed'] for r in results))


if __name__ == '__main__':
    main()