#!/usr/bin/env python3
"""Non-destructive Unicode regression audit for the supplied MC 4.6.4 modification.

Requires Linux, Python >= 3.9 and pyte. No sudo, package installation, VM startup,
network connections or changes to MC/source/user HOME. Report goes only to stdout.
"""
import argparse
import codecs
from collections import Counter
import errno
import fcntl
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time

TEXT = 'Привет, мир! Кириллица: ё Ё.\n'
PREFIX = 'Юя '
RUSSIAN_UPPER = 'АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
RUSSIAN_LOWER = 'абвгдеёжзийклмнопрстуфхцчшщъыьэюя'
RUSSIAN_ALPHABET = RUSSIAN_UPPER + '\n' + RUSSIAN_LOWER + '\n'
KEY = {'save': b'\x1bOQ', 'quit': b'\x1b[21~', 'right': b'\x1b[C',
       'left': b'\x1b[D', 'home': b'\x1b[H', 'end': b'\x1b[F',
       'delete': b'\x1b[3~', 'mark': b'\x1bOR', 'copy': b'\x1b[15~',
       'find': b'\x1b[18~', 'move': b'\x1b[17~', 'top': b'\x1b<'}
CHARSET = {'UTF-8': b'c', 'UTF-16BE': b'd', 'UTF-16LE': b'e',
           'CP1251': b'5', 'KOI8-R': b'a'}
# Hotkeys from the supplied modification's mc.charsets, not modern MC defaults.
MATRIX_CHARSET = {**CHARSET, 'CP866': b'9', 'ISO-8859-5': b'3',
                  'ISO-8859-1': b'1', 'ISO-8859-2': b'2', 'CP1250': b'4', 'KOI8-U': b'b'}
LIMIT = 4 * 1024 * 1024
pyte = None


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def command(argv, env=None, timeout=8):
    """Bounded noninteractive metadata probe; never inherit stdin."""
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                           env=env, timeout=timeout)
        return {'argv': argv, 'exit': p.returncode,
                'stdout': p.stdout.decode('utf-8', 'backslashreplace'),
                'stderr': p.stderr.decode('utf-8', 'backslashreplace')}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {'argv': argv, 'error': str(exc)}


def environment(home, diff=None):
    env = {'HOME': str(home), 'TERM': 'xterm', 'LANG': 'C.UTF-8',
           'LC_ALL': 'C.UTF-8', 'PATH': '/usr/bin:/bin', 'SHELL': '/bin/sh',
           'USER': 'mc-audit', 'LOGNAME': 'mc-audit', 'TZ': 'UTC'}
    for k, v in (diff or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    return env


def locale_probe(env):
    # Python normally coerces legacy locales at startup. Call libc explicitly and
    # restore original requested environment before probing, not Python's locale.
    code = '''import ctypes,json,os,sys,locale
env=json.loads(sys.argv[1])
for k in list(os.environ):
 if k.startswith('LC_') or k in ('LANG','LANGUAGE','LOCPATH'):os.environ.pop(k)
os.environ.update(env)
c=ctypes.CDLL(None);c.setlocale.restype=ctypes.c_char_p
r=c.setlocale(locale.LC_ALL,b'')
c.nl_langinfo.restype=ctypes.c_char_p
print(json.dumps({'setlocale':r.decode() if r else None,
 'charmap':c.nl_langinfo(locale.CODESET).decode(),'mb_cur_max':int(c.__ctype_get_mb_cur_max()),
 'mc_LANG_suffix':os.environ.get('LANG','').lower().endswith('utf-8')}))
'''
    value = command([sys.executable, '-c', code, json.dumps(env)], env)
    try:
        return json.loads(value['stdout'])
    except (KeyError, ValueError):
        return {'error': value}


def fixtures():
    texts = {
        'basic': TEXT,
        'alphabet': RUSSIAN_ALPHABET,
        'mixed': 'ABC abc 123: Привет_Ёж, тест! №42.\n',
        'long': 'Я' * 300 + '\n', 'tabs': 'Я\tЁ\tABC\tконец\n',
        'crlf': TEXT.replace('\n', '\r\n'), 'nonewline': TEXT.rstrip('\n'),
        'bom': '\ufeff' + TEXT, 'edge79': 'A' * 78 + 'ЯZ\n',
        'edge119': 'A' * 118 + 'ЯZ\n', 'page': 'строка\n' * 30 + TEXT,
        'buffer': 'A' * 8191 + 'Я' + 'Б' * 4096 + '\n',
        'combining': 'Е\u0308 е\u0308 и\u0306 й Ё ё\n',
        'wide': 'Я界Ё漢 конец\n', 'supplementary': 'Я😀Ё𝄞 конец\n',
        'nul': 'Я\0Ё\n',
    }
    data = {name: text.encode('utf-8') for name, text in texts.items()}
    data.update(invalid=b'A\xff\xfe' + TEXT.encode(), truncated='Я\n'.encode() + b'\xd0')
    return data


def scenarios():
    cases = []

    def add(id, title, **kw):
        c = dict(id=id, title=title, mode='editor', action='prepend',
                 fixture='basic', env={}, oracle='bytes', category='MC/data',
                 expected_basis='Exact file bytes after the specified edit; no font claim')
        c.update(kw)
        cases.append(c)

    locales = [
        ('baseline', {}), ('LANG only', {'LC_ALL': None}),
        ('LC_ALL only', {'LANG': None}),
        ('LC_CTYPE only', {'LANG': None, 'LC_ALL': None, 'LC_CTYPE': 'C.UTF-8'}),
        ('C.utf8 alias', {'LANG': 'C.utf8', 'LC_ALL': 'C.utf8'}),
        ('Russian', {'LANG': 'ru_RU.UTF-8', 'LC_ALL': 'ru_RU.UTF-8'}),
        ('Russian alias', {'LANG': 'ru_RU.utf8', 'LC_ALL': 'ru_RU.utf8'}),
        ('LC_ALL overrides LANG=C', {'LANG': 'C'}),
        ('LC_CTYPE overrides LANG=C', {'LANG': 'C', 'LC_ALL': None, 'LC_CTYPE': 'C.UTF-8'}),
        ('LC_ALL=C', {'LC_ALL': 'C'}), ('C', {'LANG': 'C', 'LC_ALL': 'C'}),
        ('POSIX', {'LANG': 'POSIX', 'LC_ALL': 'POSIX'}),
        ('unset', {'LANG': None, 'LC_ALL': None}), ('empty', {'LANG': '', 'LC_ALL': ''}),
        ('invalid', {'LANG': 'zz_ZZ.UTF-8', 'LC_ALL': 'zz_ZZ.UTF-8'}),
        ('LANGUAGE independent', {'LANGUAGE': 'ru'}),
        ('LC_MESSAGES independent', {'LC_ALL': None, 'LC_MESSAGES': 'C'}),
        ('LC_CTYPE overridden', {'LC_CTYPE': 'C'}), ('empty LC_ALL', {'LC_ALL': ''}),
        ('LOCPATH nonexistent', {'LOCPATH': '/nonexistent'}),
    ]
    for n, (name, env) in enumerate(locales, 1):
        add(f'L{n:02}', 'Locale: ' + name, env=env,
            oracle='observe' if 10 <= n <= 15 else 'bytes', category='locale' if 10 <= n <= 15 else 'MC/data')
    for n, term in enumerate(['xterm', 'xterm-256color', 'vt100', 'dumb', 'screen',
                              'tmux-256color', 'linux', '', None, 'audit-unknown'], 1):
        add(f'T{n:02}', f'TERM={term!r}', mode='viewer', action='view', env={'TERM': term},
            oracle='model' if n <= 2 else 'observe', category='TERM/fault injection')
    for n, flag in enumerate(['-a', '-b', '-c', '-t', '-x', '-s'], 11):
        add(f'T{n:02}', 'Option ' + flag, mode='viewer', action='view', flags=[flag], oracle='model')
    fixture_order = ['alphabet', 'mixed', 'long', 'tabs', 'crlf', 'nonewline', 'bom',
                     'edge79', 'edge119', 'page', 'buffer', 'combining', 'wide',
                     'supplementary', 'invalid', 'truncated', 'nul']
    for n, name in enumerate(fixture_order, 1):
        add(f'F{n:02}', 'Fixture: ' + name, fixture=name)
    for n, action in enumerate(['insert-middle', 'delete', 'backspace', 'home-end', 'undo',
                                'search', 'select-copy', 'resize', 'fragmented', 'noop-save',
                                'reopen', 'syntax-off'], 1):
        add(f'E{n:02}', 'Editor: ' + action, action=action)
    n = 0
    for encoding in ['UTF-16LE', 'UTF-16BE', 'CP1251', 'KOI8-R']:
        for bom in ([False, True] if encoding.startswith('UTF-16') else [False]):
            for mode in ['viewer', 'editor']:
                n += 1
                # No-input save removes terminal input-codepage ambiguity.
                add(f'C{n:02}', f'{encoding}, BOM={bom}, {mode}', mode=mode,
                    action='charset-save' if mode == 'editor' else 'charset-view',
                    encoding=encoding, bom=bom, oracle='bytes' if mode == 'editor' else 'model')
    for n, action in enumerate(['names', 'sort', 'cd', 'long', 'copy', 'rename'], 1):
        add(f'P{n:02}', 'Panels: ' + action, mode='panels', action=action)
    for n, action in enumerate(['small', 'large', 'wrap', 'horizontal-scroll', 'hex',
                                'default-handler', 'subshell', 'screen', 'tmux'], 1):
        add(f'R{n:02}', 'Viewer: ' + action, mode='viewer', action=action, oracle='model')
    for encoding in ['UTF-8', 'CP1251', 'KOI8-R', 'UTF-16LE', 'UTF-16BE']:
        add('Q-' + encoding, 'Minimal no-input charset save: ' + encoding,
            fixture='minimal', action='charset-save', encoding=encoding)
    add('Q-default', 'Default ini UTF8 edit', default_ini=True)
    for name, env in [('base', {}), ('alias', {'LANG': 'C.utf8', 'LC_ALL': 'C.utf8'}),
                      ('allonly', {'LANG': None}), ('conflict', {'LANG': 'C'})]:
        add('Q-panel-' + name, 'Panel locale: ' + name, mode='panels', action='names', env=env)
    for name in ['locale', 'terminfo', 'gconv']:
        add('N-' + name, 'Hidden runtime data: ' + name, isolation=name,
            oracle='observe', category='runtime data')
    for encoding in ['CP1251', 'KOI8-R', 'UTF-16LE']:
        add('N-gconv-' + encoding, 'Hidden gconv: ' + encoding, isolation='gconv',
            mode='viewer', action='charset-view', encoding=encoding,
            oracle='observe', category='runtime data')
    add('N-wrong-charset', 'Wrong CP1251 decoding of UTF8', mode='viewer',
        action='wrong-charset', oracle='negative-model', category='charset fault injection')
    for encoding in ['CP1251', 'KOI8-R']:
        add('X-input-' + encoding, 'Legacy typed input: ' + encoding, action='charset-type',
            encoding=encoding, oracle='observe', category='unresolved input/display semantics')
    for n, (upper, lower) in enumerate(zip(RUSSIAN_UPPER, RUSSIAN_LOWER), 1):
        add(f'A-pair-{n:02}', f'Alphabet pair: {upper}/{lower}', action='alphabet-pair',
            alphabet_pair=upper + lower,
            expected_basis='Checkpoint bytes after Delete, Backspace and reinsertion of both letters')
    for encoding in ['UTF-8', 'CP1251', 'KOI8-R', 'UTF-16LE', 'UTF-16BE']:
        for mode in ['viewer', 'editor']:
            add(f'A-{encoding}-{mode}', f'Full Russian alphabet: {encoding}, {mode}',
                fixture='alphabet', encoding=encoding, mode=mode,
                action='charset-view' if mode == 'viewer' else 'charset-save',
                oracle='model' if mode == 'viewer' else 'bytes',
                required_lines=[RUSSIAN_UPPER, RUSSIAN_LOWER])
    add('A-type', 'Type all 66 Russian letters', action='alphabet-type',
        required_lines=[RUSSIAN_UPPER, RUSSIAN_LOWER])
    add('A-path-copy', 'Copy filename containing all 66 Russian letters', mode='panels',
        action='copy', filename=RUSSIAN_UPPER + RUSSIAN_LOWER + '.txt')
    # Targeted combinations, not an uncontrolled Cartesian product. Every UTF8
    # locale gets a UTF8 control plus two different Cyrillic document encodings.
    utf8_locales = ['en_US.UTF-8', 'ru_RU.UTF-8', 'uk_UA.UTF-8', 'de_DE.UTF-8',
                    'fr_FR.UTF-8', 'pl_PL.UTF-8', 'tr_TR.UTF-8', 'ja_JP.UTF-8']
    choices = [('CP1251', 'CP866'), ('KOI8-R', 'ISO-8859-5'), ('KOI8-U', 'CP1251'),
               ('CP866', 'KOI8-R'), ('ISO-8859-5', 'CP1251'), ('KOI8-U', 'CP866'),
               ('CP1251', 'KOI8-R'), ('CP866', 'ISO-8859-5')]
    for n, (loc, encodings) in enumerate(zip(utf8_locales, choices), 1):
        for enc in ('UTF-8',) + encodings:
            for mode in ['viewer', 'editor']:
                add(f'M-U{n:02}-{enc}-{mode}', f'{loc} -> document {enc}, {mode}',
                    env={'LANG': loc, 'LC_ALL': None, 'LC_MESSAGES': 'C'},
                    required_locale=True, expected_charmap='UTF-8', fixture='alphabet',
                    encoding=enc, mode=mode, action='charset-view' if mode == 'viewer' else 'charset-save',
                    oracle='model' if mode == 'viewer' else 'bytes',
                    required_lines=[RUSSIAN_UPPER, RUSSIAN_LOWER])
    # Legacy process locales + independently specified model decoder/display
    # codepage. Characterization only: no real legacy terminal/font certification.
    legacy = [('ru_RU.CP1251', 'CP1251'), ('ru_RU.KOI8-R', 'KOI8-R'),
              ('ru_RU.CP866', 'CP866'), ('ru_RU.ISO-8859-5', 'ISO-8859-5'),
              ('uk_UA.KOI8-U', 'KOI8-U')]
    for n, (loc, display) in enumerate(legacy, 1):
        for enc in [display, 'UTF-8', 'CP1251' if display != 'CP1251' else 'KOI8-R']:
            for mode in ['viewer', 'editor']:
                add(f'M-L{n:02}-{enc}-{mode}', f'{loc} / display {display} -> {enc}, {mode}',
                    env={'LANG': loc, 'LC_ALL': None, 'LC_MESSAGES': 'C'},
                    required_locale=True, expected_charmap=display, display_encoding=display,
                    fixture='alphabet', encoding=enc, mode=mode,
                    action='charset-view' if mode == 'viewer' else 'charset-save', oracle='observe',
                    required_lines=[RUSSIAN_UPPER, RUSSIAN_LOWER], category='legacy locale/display characterization')
    western = [('de_DE.ISO-8859-1', 'ISO-8859-1', 'Grüße ÄÖÜ äöü ß\n'),
               ('fr_FR.ISO-8859-1', 'ISO-8859-1', 'été Noël français à ç oe\n'),
               ('pl_PL.ISO-8859-2', 'ISO-8859-2', 'Zażółć gęślą jaźń\n')]
    for n, (loc, enc, text) in enumerate(western, 1):
        for mode in ['viewer', 'editor']:
            add(f'M-W{n:02}-{mode}', f'{loc} / native document {enc}, {mode}',
                env={'LANG': loc, 'LC_ALL': None, 'LC_MESSAGES': 'C'},
                required_locale=True, expected_charmap=enc, display_encoding=enc,
                fixture_text=text, encoding=enc, mode=mode,
                action='charset-view' if mode == 'viewer' else 'charset-save', oracle='observe',
                required_lines=text.splitlines(), category='Western locale control; not Cyrillic representability')
    for n, (env, enc) in enumerate([
            ({'LANG': 'de_DE.UTF-8', 'LC_ALL': 'ru_RU.UTF-8'}, 'CP866'),
            ({'LANG': 'C', 'LC_ALL': None, 'LC_CTYPE': 'ru_RU.UTF-8'}, 'ISO-8859-5'),
            ({'LANG': 'en_US.UTF-8', 'LC_ALL': 'C.UTF-8', 'LANGUAGE': 'ru'}, 'KOI8-U'),
            ({'LANG': 'ru_RU.UTF-8', 'LC_ALL': 'C.UTF-8'}, 'UTF-16LE'),
            ({'LANG': 'ja_JP.UTF-8', 'LC_ALL': 'C.UTF-8'}, 'UTF-16BE')], 1):
        add(f'M-P{n:02}', f'Locale precedence / document {enc}', env=env,
            required_locale=True, expected_charmap='UTF-8', encoding=enc,
            fixture='alphabet', action='charset-save', required_lines=[RUSSIAN_UPPER, RUSSIAN_LOWER])
    for id, title in [('GUI-xterm', 'Real xterm/font'), ('GUI-Konsole', 'Real Konsole/font'),
                       ('GUI-VTE', 'Real VTE/font'), ('GUI-VSCode', 'VS Code renderer'),
                       ('CONSOLE', 'Real Linux kernel console'), ('SSH', 'SSH guest PTY'),
                       ('SERIAL', 'Guest serial transport')]:
        add(id, title, blocked='Needs an explicitly selected external session/VM/renderer; '
            'a binary path alone cannot provision or validate it safely')
    return cases


class Blocked(Exception):
    pass


class DriverError(Exception):
    pass


class Session:
    def __init__(self, directory, argv, env, rows, cols, timeout, pace, output_encoding='UTF-8'):
        self.directory, self.events, self.raw = directory, [], bytearray()
        self.screen = pyte.Screen(cols, rows)
        self.stream = pyte.Stream(self.screen)
        self.decoder = codecs.getincrementaldecoder(output_encoding)(errors='replace')
        self.deadline = time.monotonic() + timeout
        self.pace = pace
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))

        def setup():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        try:
            self.process = subprocess.Popen(argv, cwd=directory, env=env, stdin=slave,
                                            stdout=slave, stderr=slave, preexec_fn=setup)
        except BaseException:
            os.close(self.master)
            raise
        finally:
            os.close(slave)
        self.events.append(dict(event='start', rows=rows, cols=cols))

    def drain(self, seconds):
        end = time.monotonic() + seconds * self.pace
        while time.monotonic() < end:
            if time.monotonic() > self.deadline:
                raise DriverError('case timeout; UI/key/transport must be checked before MC attribution')
            if not select.select([self.master], [], [], min(.03, max(0, end-time.monotonic())))[0]:
                continue
            try:
                data = os.read(self.master, 65536)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    break
                raise
            if not data:
                break
            self.raw.extend(data)
            if len(self.raw) > LIMIT:
                raise DriverError('PTY output limit exceeded')
            self.stream.feed(self.decoder.decode(data))

    def send(self, data, wait=.18):
        self.events.append(dict(event='input', hex=data.hex(), wait=wait * self.pace))
        if self.process.poll() is not None:
            return
        offset = 0
        while offset < len(data):
            offset += os.write(self.master, data[offset:])
        self.drain(wait)

    def snapshot(self, label):
        text = '\n'.join(self.screen.display) + '\n'
        (self.directory / (label + '.txt')).write_text(text, encoding='utf-8')
        write_json(self.directory / (label + '.cursor.json'),
                   dict(x=self.screen.cursor.x, y=self.screen.cursor.y))
        return text

    def resize(self, rows, cols):
        fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
        self.screen.resize(rows, cols)
        if self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGWINCH)
        self.events.append(dict(event='resize', rows=rows, cols=cols))
        self.drain(.3)

    def close(self):
        forced = self.process.poll() is None
        if forced:
            try:
                self.process.wait(timeout=.8 * self.pace)
                forced = False
            except subprocess.TimeoutExpired:
                pass
        # Own process group only. Also clean residual children after leader exit.
        try:
            os.killpg(self.process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait(timeout=2)
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        os.close(self.master)
        (self.directory / 'terminal.raw').write_bytes(self.raw)
        write_json(self.directory / 'events.json', self.events)
        return dict(exit=self.process.returncode, forced=forced)


def select_charset(s, encoding):
    s.send(b'\x14', .3)
    dialog = s.snapshot('charset-dialog')
    if 'codepage' not in dialog.lower():
        raise DriverError('Ctrl-T did not open a codepage dialog')
    s.send(MATRIX_CHARSET[encoding], .3)  # Hotkey ACCEPTS the dialog; no extra Enter!
    text = s.snapshot('charset-selected')
    if 'Choose codepage' in text:
        raise DriverError('codepage hotkey did not close dialog')
    return text


def save(s):
    s.send(KEY['save'], .3)
    dialog = s.snapshot('save-dialog')
    # Long cwd/filename may clip the prompt's initial "Confirm". Require the
    # question plus Save/Cancel buttons, not arbitrary text inside the fixture.
    if ('Confirm save file?' in dialog or
            ('save file?' in dialog.lower() and '[ Save ]' in dialog and '[ Cancel ]' in dialog)):
        s.send(b'\r', .3)
    text = s.snapshot('saved')
    if 'Error' in text and ('save' in text.lower() or 'write' in text.lower()):
        raise DriverError('save error dialog; inspect runtime permissions/configuration')


def runtime_wrapper(c, argv, d):
    if not c.get('isolation'):
        return argv
    if not shutil.which('bwrap'):
        raise Blocked('bubblewrap is not installed')
    probe = command(['bwrap', '--ro-bind', '/', '/', '--', '/bin/true'])
    if probe.get('exit') != 0:
        raise Blocked('bubblewrap/user namespaces unavailable: ' + str(probe))
    paths = {'locale': ['/usr/lib/locale'],
             'terminfo': ['/usr/share/terminfo', '/etc/terminfo', '/usr/lib/terminfo'],
             'gconv': ['/usr/lib/x86_64-linux-gnu/gconv', '/usr/lib64/gconv', '/usr/lib/gconv']}
    mounts = sorted({str(Path(p).resolve()) for p in paths[c['isolation']] if Path(p).is_dir()})
    if not mounts:
        raise Blocked('runtime data directories not located on this OS')
    wrapper = ['bwrap', '--die-with-parent', '--ro-bind', '/', '/', '--bind', str(d), str(d),
               '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp']
    # Cases under /tmp must remain writable/visible after covering /tmp.
    wrapper += ['--bind', str(d), str(d)]
    for mount in mounts:
        wrapper += ['--tmpfs', mount]
    return wrapper + ['--'] + argv


def execute(c, binary, d, args):
    if c.get('blocked'):
        raise Blocked(c['blocked'])
    home = d / 'home'
    cfg = home / '.mc-4.6.4'
    cfg.mkdir(parents=True)
    if c['action'] != 'default-handler':
        (cfg / 'bindings').write_text('default/*\n\tView=\n', encoding='utf-8')
    if not c.get('default_ini'):
        (cfg / 'ini').write_text('[Midnight-Commander]\neditor_syntax_highlighting=' +
            ('0' if c['action'] == 'syntax-off' else '1') + '\n[Misc]\ndisplay_codepage=' +
            c.get('display_encoding', 'UTF-8') + '\n', encoding='utf-8')
    env = environment(home, c['env'])
    probe = locale_probe(env)
    write_json(d / 'locale.json', probe)
    def canonical_encoding(value):
        try:
            return codecs.lookup(value).name
        except LookupError:
            return value.lower()
    if c.get('required_locale') and (not probe.get('setlocale') or
            canonical_encoding(probe.get('charmap', '')) != canonical_encoding(c['expected_charmap'])):
        raise Blocked('requested locale/charmap unavailable: ' + str(probe))
    if not c.get('required_locale') and c['oracle'] not in ('observe',) and (not probe.get('setlocale') or probe.get('charmap') != 'UTF-8'):
        raise Blocked('requested effective UTF8 locale unavailable: ' + str(probe))
    data = fixtures().get(c['fixture'], 'Я\n'.encode())
    encoding = c.get('encoding', 'UTF-8')
    if c.get('encoding'):
        data = c.get('fixture_text', 'Я\n' if c['fixture'] == 'minimal' else
                     fixtures()[c['fixture']].decode('utf-8')).encode(encoding)
        if c.get('bom'):
            data = (b'\xff\xfe' if encoding == 'UTF-16LE' else b'\xfe\xff') + data
    if c['action'] == 'alphabet-pair':
        data = ('[' + c['alphabet_pair'] + ']\n').encode()
    elif c['action'] == 'alphabet-type':
        data = b'END\n'
    path = d / 'текст с пробелом.txt'
    path.write_bytes(data)
    (d / 'fixture.bin').write_bytes(data)
    action, mode = c['action'], c['mode']
    argv = [str(binary), '-U' if action == 'subshell' else '-u', '-d'] + c.get('flags', [])
    src, dst = d / 'src', d / 'dst'
    name = 'Я' * 110 + '.txt' if action == 'long' and mode == 'panels' else 'Я файл.txt'
    name = c.get('filename', name)
    if mode == 'panels':
        src.mkdir(); dst.mkdir()
        (src / name).write_bytes(data)
        if action == 'sort':
            for n in ['A.txt', 'Ё.txt', 'а.txt', 'е.txt']:
                (src / n).write_bytes(data)
        if action == 'cd':
            (src / 'каталог с пробелом').mkdir()
            (src / 'каталог с пробелом' / 'маркер.txt').write_bytes(data)
        argv += [str(src), str(dst)]
    else:
        argv += ['-e' if mode == 'editor' else '-v', str(path)]
    if action in ('screen', 'tmux'):
        if not shutil.which(action):
            raise Blocked(action + ' is not installed')
        argv = (['screen', '-S', 'mc-audit-' + d.name, '-m'] if action == 'screen' else
                ['tmux', '-S', str(d / 'tmux.sock'), '-f', '/dev/null', 'new-session']) + argv
    argv = runtime_wrapper(c, argv, d)
    if args.trace:
        if shutil.which('strace'):
            argv = ['strace', '-f', '-s', '160', '-o', str(d / 'strace.log')] + argv
    rows, cols = (12, 40) if action == 'small' else ((45, 160) if action == 'large' else (30, 120))
    write_json(d / 'command.json', dict(argv=argv, env=env, cwd=str(d), rows=rows, cols=cols,
                                      output_encoding=c.get('display_encoding', 'UTF-8'), case=c))
    # A direct-print pyte control, not another terminal or font oracle.
    direct = pyte.Screen(cols, rows)
    control = data.replace(b'\n', b'\r\n')
    output_encoding = c.get('display_encoding', 'UTF-8')
    pyte.Stream(direct).feed(control.decode(output_encoding, errors='replace'))
    (d / 'direct.raw').write_bytes(control)
    (d / 'direct-model.txt').write_text('\n'.join(direct.display), encoding='utf-8')
    s = Session(d, argv, env, rows, cols, args.timeout, args.pace, output_encoding)
    expected, text, checks = data, '', {}
    error = None
    try:
        s.drain(.65)
        initial = s.snapshot('initial')
        text = initial
        running = s.process.poll() is None
        if not running and c['oracle'] != 'observe':
            raise DriverError('MC exited before interaction; inspect initial screen/runtime data')
        if running and action.startswith('charset-'):
            text = select_charset(s, encoding)
        elif running and action == 'wrong-charset':
            text = select_charset(s, 'CP1251')
        if running and mode == 'editor':
            if action == 'alphabet-pair':
                upper, lower = c['alphabet_pair']
                checkpoints = []
                def checkpoint(label, wanted):
                    save(s)
                    got = path.read_bytes()
                    (d / (label + '-actual.bin')).write_bytes(got)
                    (d / (label + '-expected.bin')).write_bytes(wanted)
                    checkpoints.append(dict(stage=label, exact=got == wanted,
                                            actual_hex=got.hex(), expected_hex=wanted.hex()))
                s.send(KEY['right']); s.send(KEY['delete'])
                checkpoint('delete-upper', ('[' + lower + ']\n').encode())
                s.send(KEY['right']); s.send(b'\x7f')
                checkpoint('backspace-lower', b'[]\n')
                s.send((upper + lower).encode())
                checkpoint('reinsert-pair', data)
                checks['alphabet_checkpoints'] = checkpoints
                checks['alphabet_checkpoints_exact'] = all(p['exact'] for p in checkpoints)
                expected = data
            elif action == 'alphabet-type':
                s.send(RUSSIAN_UPPER.encode()); s.send(b'\r')
                s.send(RUSSIAN_LOWER.encode()); s.send(b'\r')
                expected = RUSSIAN_ALPHABET.encode() + data
            elif action in ('prepend', 'syntax-off', 'fragmented', 'resize', 'reopen'):
                if action == 'fragmented':
                    for byte in PREFIX.encode():
                        s.send(bytes([byte]), .08)
                else:
                    s.send(PREFIX.encode())
                expected = PREFIX.encode() + data
            elif action == 'charset-type':
                s.send(KEY['top']); s.send(PREFIX.encode())
                expected = PREFIX.encode(encoding) + data
            elif action == 'insert-middle':
                s.send(KEY['right'] * 2); s.send('Я'.encode())
                expected = 'ПрЯивет, мир! Кириллица: ё Ё.\n'.encode()
            elif action in ('delete', 'backspace'):
                if action == 'backspace':
                    s.send(KEY['right']); s.send(b'\x7f')
                else:
                    s.send(KEY['delete'])
                expected = data.decode()[1:].encode()
            elif action == 'home-end':
                s.send(KEY['end']); s.send('Я'.encode())
                expected = data.rstrip(b'\n') + 'Я\n'.encode()
            elif action == 'undo':
                s.send('Я'.encode()); s.send(b'\x15')
            elif action == 'search':
                s.send(KEY['find'], .3)
                if 'Search' not in s.snapshot('search-dialog'):
                    raise DriverError('F7 did not open Search')
                s.send('мир'.encode()); s.send(b'\r', .3)
                found = s.snapshot('search-result')
                checks['search_not_rejected'] = 'not found' not in found.lower()
                checks['search_scope'] = 'Dialog smoke + unchanged bytes; exact match offset is not asserted'
            elif action == 'select-copy':
                s.send(KEY['mark']); s.send(KEY['right'] * 2)
                s.send(KEY['mark']); s.send(KEY['copy'])
                expected = 'ПрПривет, мир! Кириллица: ё Ё.\n'.encode()
            if action == 'resize':
                s.resize(18, 60); s.snapshot('resized'); s.resize(35, 130)
            text = s.snapshot('modified')
            save(s)
        elif running and mode == 'viewer':
            if action == 'wrap':
                s.send(KEY['save'])
            elif action == 'horizontal-scroll':
                s.send(KEY['right'] * 10)
            elif action == 'hex':
                s.send(b'\x1bOS')  # Viewer F4, not editor F3.
                checks['hex_model'] = bool(re.search(r'0000000', s.snapshot('hex')))
            s.snapshot('final')
        elif running and mode == 'panels':
            if action == 'cd':
                s.send(('cd ' + str(src / 'каталог с пробелом')).encode())
                s.send(b'\r', .3)
                checks['path_visible'] = 'маркер.txt' in s.snapshot('cd')
            else:
                s.send(b'\x1b[B')
                if action in ('copy', 'rename'):
                    s.send(KEY['copy'] if action == 'copy' else KEY['move'], .3)
                    dialog = s.snapshot('file-dialog')
                    if ('Copy' if action == 'copy' else 'Move') not in dialog:
                        raise DriverError('file operation dialog not reached')
                    if action == 'rename':
                        s.send(b'\x01'); s.send(b'\x0b')
                        s.send(str(src / 'Ё новое.txt').encode())
                    s.send(b'\r', .4)
            text = s.snapshot('panels-final')
        if running:
            s.send(KEY['quit'], .25)
            if mode == 'panels' and s.process.poll() is None:
                s.snapshot('quit-dialog'); s.send(b'\r', .25)
    except Exception as exc:
        error = str(exc)
    finally:
        result = s.close()
        # tmux server intentionally detaches into its own group; terminate this
        # unique socket only, never the user's default server.
        if action == 'tmux':
            command(['tmux', '-S', str(d / 'tmux.sock'), 'kill-server'])
    actual = path.read_bytes()
    (d / 'actual.bin').write_bytes(actual)
    (d / 'expected.bin').write_bytes(expected)
    exact = actual == expected
    # MC explicitly adds BOM when saving UTF16. Permit that addition, but require
    # correct codepoints/content; raw byte difference is still separately reported.
    equivalent = exact
    if action == 'charset-save' and encoding.startswith('UTF-16'):
        try:
            bom = b'\xff\xfe' if encoding == 'UTF-16LE' else b'\xfe\xff'
            def decoded(value):
                return (value[2:] if value.startswith(bom) else value).decode(encoding)
            equivalent = decoded(actual) == decoded(expected)
        except UnicodeError:
            equivalent = False
    if mode == 'panels':
        target = dst / name if action == 'copy' else (src / 'Ё новое.txt' if action == 'rename' else src / name)
        equivalent = target.exists() and target.read_bytes() == data
        if action == 'rename':
            equivalent = equivalent and not (src / name).exists()
        if action == 'cd':
            equivalent = equivalent and checks.get('path_visible', False)
        checks.update(src_names=sorted(p.name for p in src.iterdir()), dst_names=sorted(p.name for p in dst.iterdir()))
        if target.exists():
            (d / 'operation-result.bin').write_bytes(target.read_bytes())
    visible = ('Привет' in text or 'Я файл.txt' in text)
    if action == 'charset-view':
        visible = 'Привет' in text
    if c.get('required_lines'):
        checks['required_lines_present'] = {line: line in text for line in c['required_lines']}
        visible = all(checks['required_lines_present'].values())
    normal = result['exit'] == 0 and not result['forced']
    if c['oracle'] == 'observe':
        status = 'OBSERVED' if not error else 'BLOCKED'
    elif error or result['forced']:
        status = 'BLOCKED'
    else:
        ok = equivalent if c['oracle'] == 'bytes' else (visible and actual == data)
        if c['oracle'] == 'negative-model':
            ok = not visible and actual == data
        if action == 'hex':
            ok = ok and checks.get('hex_model', False)
        if action == 'search':
            ok = ok and checks.get('search_not_rejected', False)
        if action == 'alphabet-pair':
            ok = ok and checks.get('alphabet_checkpoints_exact', False)
        if c.get('required_lines'):
            ok = ok and visible
        status = 'PASS' if ok and normal else 'FAIL'
    result.update(status=status, error=error, exact_bytes=exact, equivalent_content=equivalent,
                  visible_model=visible, fixture_sha256=digest(data), expected_sha256=digest(expected),
                  actual_sha256=digest(actual), checks=checks,
                  expected_hex=expected[:96].hex(), actual_hex=actual[:96].hex())
    if c.get('required_locale'):
        result['locale_probe'] = probe
        result['display_encoding'] = output_encoding
        result['document_encoding'] = encoding
    if action == 'reopen' and status == 'PASS':
        rd = d / 'reopened'; rd.mkdir()
        ra = [str(binary), '-u', '-d', '-v', str(path)]
        write_json(rd / 'command.json', dict(argv=ra, env=env, cwd=str(rd)))
        viewer = Session(rd, ra, env, rows, cols, args.timeout, args.pace)
        try:
            viewer.drain(.65)
            result['reopen_visible'] = 'Юя Привет' in viewer.snapshot('initial')
            viewer.send(KEY['quit'])
        finally:
            rv = viewer.close()
        if not result['reopen_visible'] or rv['exit'] != 0 or rv['forced']:
            result['status'] = 'FAIL'
    write_json(d / 'result.json', result)
    return result


def binary_info(binary):
    env = environment('/nonexistent')
    info = dict(path=str(binary), sha256=digest(binary.read_bytes()),
                version=command([str(binary), '--version'], env),
                datadir=command([str(binary), '-f'], env))
    if shutil.which('readelf'):
        elf = command(['readelf', '-lW', str(binary)])
        dynamic = command(['readelf', '-dW', str(binary)])
        info['elf'] = elf
        info['dynamic_section'] = dynamic
        info['static_elf'] = (elf.get('exit') == 0 and dynamic.get('exit') == 0 and
                              'INTERP' not in elf['stdout'] and '(NEEDED)' not in dynamic['stdout'])
    roots = re.findall(r'(/[^\s()]+)', info['datadir'].get('stdout', ''))
    info['data_paths'] = {p: Path(p).is_dir() for p in roots}
    info['charsets_found'] = any((Path(p) / 'mc.charsets').is_file() for p in roots)
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('binary', type=Path, nargs='?', help='Full installed prefix/bin/mc')
    ap.add_argument('--dynamic', type=Path, help='Optional SAME-SOURCE dynamic control; provenance is your responsibility')
    ap.add_argument('--evidence', type=Path, help='Preserve artifacts in a NEW directory; otherwise temporary files are removed')
    ap.add_argument('--json', action='store_true', help='One JSON report on stdout, no progress lines')
    ap.add_argument('--list', action='store_true', help='List scenario IDs without launching MC or requiring pyte')
    ap.add_argument('--only', help='Comma-separated IDs/prefixes, e.g. L,E,C,Q-UTF')
    ap.add_argument('--repeat', type=int, default=2, help='Independent HOME runs per case (default: 2)')
    ap.add_argument('--timeout', type=float, default=20, help='Per PTY session deadline, seconds (default: 20)')
    ap.add_argument('--pace', type=float, default=1, help='Multiply UI settling delays for slow machines (>=1)')
    ap.add_argument('--trace', action='store_true', help='Capture strace when installed (only kept with --evidence)')
    args = ap.parse_args()
    cases = scenarios()
    if args.only:
        prefixes = [s.strip() for s in args.only.split(',') if s.strip()]
        if not prefixes or any(not any(c['id'].startswith(p) for c in cases) for p in prefixes):
            ap.error('--only contains an empty/unknown scenario prefix')
        cases = [c for c in cases if any(c['id'].startswith(p) for p in prefixes)]
    if args.list:
        for c in cases:
            print(c['id'] + '\t' + c['title'] + '\t' + c['oracle'])
        return 0
    if not args.binary:
        ap.error('binary is required unless --list is used')
    if (not 1 <= args.repeat <= 10 or not math.isfinite(args.timeout) or
            not math.isfinite(args.pace) or args.timeout < 3 or args.pace < 1):
        ap.error('require repeat=1..10, timeout>=3, pace>=1')
    global pyte
    try:
        import pyte as model
        pyte = model
    except ImportError:
        message = ('Python dependency pyte is missing. Debian: apt install python3-pyte; '
                   'or install pyte in your own virtualenv (see README.md).')
        print(json.dumps(dict(error=message)) if args.json else 'ERROR: ' + message)
        return 2
    binaries = {}
    for label, path in [('static', args.binary), ('dynamic', args.dynamic)]:
        if path is None:
            continue
        path = path.expanduser().resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            ap.error('not an executable file: ' + str(path))
        binaries[label] = path
    if args.evidence:
        root = args.evidence.expanduser().resolve()
        root.mkdir(parents=True, exist_ok=False)
        temporary = None
    else:
        temporary = tempfile.TemporaryDirectory(prefix='mc-unicode-audit-')
        root = Path(temporary.name)
    report = dict(schema=1, scope='Supplied MC 4.6.4 modification; PTY/model is NOT renderer certification',
                  environment=dict(platform=sys.platform, python=sys.version, uname=list(os.uname()),
                                   pyte=importlib.metadata.version('pyte'),
                                   locales=command(['locale', '-a']),
                                   tools={x: shutil.which(x) for x in ['bwrap', 'strace', 'screen', 'tmux', 'gcc', 'readelf']}),
                  binaries={}, results=[], limitations=[
                      'Source identity/configure equivalence cannot be inferred from executable path/version.',
                      'OBSERVED is characterization, not PASS and not a confirmed bug.',
                      'FAIL is a regression candidate; inspect data/env/UI controls before attribution.',
                      'Search: dialog + file preservation smoke, not exact match-offset proof.',
                      'Sort: names/bytes recorded, no Russian collation conformance promise.',
                      'Subshell: -U viewer startup only; no interactive shell workflow.',
                      'Default handlers: .txt only; no universal external helper coverage.',
                      'Combining/CJK/emoji byte preservation is tested, not grapheme/width conformance.',
                      'GUI/font, SSH and serial provisioning are intentionally not automatic with a binary-only invocation.',
                      'Legacy locale/display combinations use an explicit model decoder, not a real legacy terminal; OBSERVED only.',
                      'No root privileges, installs, network or global locale/console changes are performed.'])
    try:
        for label, binary in binaries.items():
            info = binary_info(binary)
            report['binaries'][label] = info
            if not args.json:
                print(f'\nMC Unicode audit [{label}] ' + json.dumps(str(binary)), flush=True)
                print('SHA256: ' + info['sha256'], flush=True)
                print('Static ELF: ' + str(info.get('static_elf', 'unknown')), flush=True)
                print('Version: ' + json.dumps(info['version'].get('stdout', ''), ensure_ascii=True), flush=True)
                print('Data paths: ' + json.dumps(info['data_paths'], ensure_ascii=True), flush=True)
                print('Available locales: ' + json.dumps(report['environment']['locales'].get('stdout', ''), ensure_ascii=True), flush=True)
                print('Tools: ' + json.dumps(report['environment']['tools']), flush=True)
                if label == 'static' and info.get('static_elf') is False:
                    print('WARNING: supplied primary binary is not a fully static ELF; '
                          'the checks still run, but cannot establish static behavior.', flush=True)
                if not info['charsets_found']:
                    print('WARNING: mc.charsets not found in embedded data paths; full installation may be missing.', flush=True)
            compatible = '4.6.4' in info['version'].get('stdout', '')
            for c in cases:
                runs = []
                for n in range(1, args.repeat + 1):
                    d = root / label / f'{c["id"]}-r{n}'
                    d.mkdir(parents=True)
                    try:
                        if not compatible:
                            raise Blocked('Unsupported MC version/keymap/config layout; target is supplied 4.6.4 modification')
                        if not info['charsets_found'] and c['action'].startswith('charset-'):
                            raise Blocked('mc.charsets missing from embedded runtime prefix')
                        r = execute(c, binary, d, args)
                    except Blocked as exc:
                        r = dict(status='BLOCKED', error=str(exc))
                    except Exception as exc:
                        r = dict(status='ERROR', error=repr(exc), category='harness/infrastructure')
                    r.update(id=c['id'], build=label, repeat=n, category=r.get('category', c['category']))
                    write_json(d / 'result.json', r)
                    runs.append(r)
                    if r['status'] == 'BLOCKED' and (c.get('blocked') or 'unavailable' in (r.get('error') or '') or 'not installed' in (r.get('error') or '')):
                        break
                statuses = [r['status'] for r in runs]
                status = statuses[0] if len(set(statuses)) == 1 else 'UNSTABLE'
                entry = dict(id=c['id'], title=c['title'], build=label, status=status,
                             oracle=c['oracle'], category=c['category'], runs=runs)
                report['results'].append(entry)
                if not args.json:
                    note = runs[-1].get('error') or ''
                    if status == 'OBSERVED':
                        note += 'exit=' + str(runs[-1].get('exit')) + '; forced=' + str(runs[-1].get('forced'))
                        note += '; exact=' + str(runs[-1].get('exact_bytes')) + '; model_visible=' + str(runs[-1].get('visible_model'))
                    if status in ('FAIL', 'UNSTABLE'):
                        note += f' exact={sum(r.get("exact_bytes", False) for r in runs)}/{len(runs)}; '
                        note += 'actual=' + str(runs[-1].get('actual_hex', '')) + ' expected=' + str(runs[-1].get('expected_hex', ''))
                        failed_stages = [p['stage'] for p in runs[-1].get('checks', {}).get('alphabet_checkpoints', [])
                                         if not p['exact']]
                        if failed_stages:
                            note += '; failed alphabet checkpoints=' + ','.join(failed_stages)
                    # JSON escaping prevents malicious terminal sequences from diagnostics/paths.
                    print(f'{status:8} {label}/{c["id"]} {c["title"]} [{len(runs)} run(s)] ' +
                          json.dumps(note, ensure_ascii=True), flush=True)
        report['counts'] = dict(Counter(r['status'] for r in report['results']))
        report['comparisons'] = []
        if args.dynamic:
            by_id = {(r['build'], r['id']): r for r in report['results']}
            for c in cases:
                a, b = by_id['static', c['id']], by_id['dynamic', c['id']]
                if a['status'] != b['status']:
                    report['comparisons'].append(dict(id=c['id'], static=a['status'], dynamic=b['status'],
                        conclusion='Difference observed, not static-specific root cause proof'))
        report['evidence'] = str(root) if args.evidence else 'temporary artifacts removed after report'
        write_json(root / 'report.json', report)
        if args.json:
            print(json.dumps(report, ensure_ascii=True, indent=2))
        else:
            print('\nSUMMARY: ' + json.dumps(report['counts'], sort_keys=True))
            print('Scenarios per binary: ' + str(len(cases)) + '; real renderers certified: 0; model: pyte')
            print('Evidence: ' + json.dumps(report['evidence']))
            print('Dynamic comparison: ' + (json.dumps(report['comparisons']) if args.dynamic else 'BLOCKED (no --dynamic)'))
            print('LIMITATIONS:')
            for note in report['limitations']:
                print(' - ' + note)
        return 1 if any(r['status'] in ('FAIL', 'ERROR', 'UNSTABLE') for r in report['results']) else (
            2 if any(r['status'] == 'BLOCKED' for r in report['results']) else 0)
    finally:
        if temporary:
            temporary.cleanup()


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('INTERRUPTED: audit stopped; active case processes cleaned up.')
        raise SystemExit(130)
    except (OSError, ValueError) as exc:
        print('ERROR: ' + json.dumps(str(exc)))
        raise SystemExit(2)