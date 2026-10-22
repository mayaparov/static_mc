#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""UTF16 decoder recovery/undo and legacy cursor/delete/viewer controls."""
import argparse
import json
from pathlib import Path

from regression_input import Session


def exercise(binary, directory, encoding, key, bom):
    directory.mkdir()
    file = directory/'input.txt'
    text = 'АёЯ\n'
    marker = {'utf-16-le': b'\xff\xfe', 'utf-16-be': b'\xfe\xff'}.get(encoding, b'')
    file.write_bytes((marker if bom else b'')+text.encode(encoding))
    session = Session(binary, directory, file)
    session.charset(key)
    checks = []
    for column in range(4):
        screen = session.snap(f'cursor-{column}')
        positioned = (session.screen.cursor.x, session.screen.cursor.y) == (column, 1)
        checks.append(dict(step=f'cursor-{column}', actual=[session.screen.cursor.x, session.screen.cursor.y],
                           passed=positioned))
        if column != 3:
            session.send(b'\x1b[C')
    session.send(b'\x1b[H')

    def check(label, expected, cursor=None):
        screen = session.snap(label)
        visible = expected.rstrip('\n') in screen
        positioned = cursor is None or (session.screen.cursor.x, session.screen.cursor.y) == cursor
        checks.append(dict(step=label, visible=visible, cursor=positioned,
                           passed=visible and positioned))

    session.send(b'\x1b[C')
    session.send(b'\x1b[3~')  # delete ё, one logical character
    check('delete', 'АЯ\n')
    session.send(b'\x15')  # Ctrl+U undo
    check('undo-delete', text)
    session.send(b'\x1b[C')
    session.send(b'\x7f')  # backspace ё
    check('backspace', 'АЯ\n')
    session.send(b'\x15')
    check('undo-backspace', text)
    session.charset('')  # top/home only, do not select source encoding again
    session.send(b'\xd0')
    session.drain(.5)  # incomplete terminal byte must not hang or insert anything
    pending_screen = session.snap('pending-prefix')
    checks.append(dict(step='pending-prefix', passed=text.rstrip('\n') in pending_screen
                       and session.process.poll() is None))
    session.send(b'X')  # invalid prefix then independent ASCII retry
    check('invalid-prefix-recovery', 'X'+text)
    session.send(b'\xd1')
    session.send(b'\x1b[C')
    session.send(b'\x1b[D')  # command resets pending decoder state
    session.send('ё'.encode())
    check('command-reset', 'Xё'+text)
    session.save()
    exact = file.read_bytes() == marker+('Xё'+text).encode(encoding)
    clean = session.close()
    saved = file.read_bytes()
    reopen = Session(binary, directory, file)
    reopen.charset(key)
    reopened = 'Xё'+text.rstrip('\n') in reopen.snap('reopened')
    reopen.save()
    clean = reopen.close('reopen') and clean
    return dict(case=directory.name, checks=checks, exact_bytes=exact, reopened=reopened, clean_exit=clean,
                stable_reopen_bytes=file.read_bytes() == saved,
                passed=all(c['passed'] for c in checks) and exact and reopened and clean and file.read_bytes() == saved)


def viewer(binary, directory, encoding, key):
    directory.mkdir()
    file=directory/'input.txt'
    text='АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ\nабвгдеёжзийклмнопрстуфхцчшщъыьэюя\n'
    original=text.encode(encoding)
    file.write_bytes(original)
    session=Session(binary,directory,file,mode='-v')
    session.send(b'\x14')
    session.send(key.encode())
    screen=session.snap('viewer')
    displayed=all(line in screen for line in text.splitlines())
    clean=session.close()
    return dict(case=directory.name, displayed=displayed, clean_exit=clean,
                passed=displayed and clean and file.read_bytes()==original)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    results=[]
    for encoding,key in [('utf-16-le','e'),('utf-16-be','d'),('utf-8',''),
                         ('cp1251','5'),('koi8-r','a'),('koi8-u','b'),('cp866','9'),('iso8859-5','3')]:
        for bom in ([False,True] if encoding.startswith('utf-16') else [False]):
            result=exercise(args.binary.resolve(),args.output.resolve()/f'{encoding}-{int(bom)}',encoding,key,bom)
            results.append(result)
            print(json.dumps(result,ensure_ascii=False),flush=True)
    for encoding,key in [('cp1251','5'),('koi8-r','a'),('koi8-u','b'),('cp866','9'),('iso8859-5','3')]:
        result=viewer(args.binary.resolve(),args.output.resolve()/f'viewer-{encoding}',encoding,key)
        results.append(result)
        print(json.dumps(result),flush=True)
    (args.output/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    raise SystemExit(not all(r['passed'] for r in results))


if __name__=='__main__':
    main()