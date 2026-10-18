#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compile the supplied source's real editor I/O with a small buffer/VFS adapter.

No external audit code is copied. Generated C includes MC functions and therefore
retains MC's GPL-2.0-or-later terms; it is only written in the output directory.
Usage: regression_eof.py --source SOURCE_ROOT --output NEW_DIRECTORY
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


ADAPTER = r'''
#define UTF8 1
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <uchar.h>
#include <locale.h>
#include <limits.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#define TEMP_BUF_LEN 1024
#define O_BINARY 0
#define mc_open open
#define mc_read read
#define mc_close close
#define g_malloc malloc
#define g_free free
#define _(s) s
#define TRUE 1
typedef wchar_t mc_wchar_t;
typedef struct { long curs1, last_byte; wchar_t data[140000]; } WEdit;
typedef struct { char *str; } GString;
int glbl_cpsource_isUTF16BE, glbl_cpsource_isUTF16LE;
char *edit_get_filter(const char *s) { return NULL; }
void edit_insert(WEdit *e, wchar_t c) {
 if (e->curs1 >= 140000) abort();
 e->data[e->curs1++] = c; e->last_byte = e->curs1;
}
wchar_t edit_get_byte(WEdit *e, long i) { return e->data[i]; }
void edit_cursor_move(WEdit *e, long n) { (void)e; (void)n; }
GString *g_string_new(void *p) { abort(); }
void g_string_printf(GString *s, const char *f, ...) { abort(); }
void g_string_free(GString *s, int b) { abort(); }
void edit_error_dialog(const char *s, const char *t) { abort(); }
'''

MAIN = r'''
int main(int argc, char **argv) {
 WEdit e = {0}; FILE *f; long n;
 if (!setlocale(LC_ALL, "C.UTF-8")) return 77;
 if (argv[3][0] == 's') {
  f = fopen(argv[1], "rb"); if (!f) return 2;
  edit_insert_stream(&e, f); fclose(f);
 } else if (!edit_insert_file(&e, argv[1])) return 3;
 fprintf(stderr, "loaded=%ld last=%x\n", e.last_byte,
         e.last_byte ? (unsigned)e.data[e.last_byte-1] : 0);
 if (argv[4][0] == 'i') {
  memmove(e.data+1,e.data,e.last_byte*sizeof(wchar_t));
  e.data[0]='X'; e.last_byte++;
 } else if (argv[4][0] == 'd' && e.last_byte) {
  e.last_byte--; memmove(e.data,e.data+1,e.last_byte*sizeof(wchar_t));
 }
 f = fopen(argv[2], "wb"); if (!f) return 4;
 n = edit_write_stream(&e, f);
 if (fclose(f) || n != e.last_byte) return 5;
 return 0;
}
'''


def generate(source):
    text = (source / 'edit/edit.c').read_text()
    header = (source / 'src/charsets.h').read_text()
    offset = next(line for line in header.splitlines() if 'BINARY_CHAR_OFFSET =' in line)
    start = text.find('/* Decode UTF-16 bytes')
    if start >= 0:
        start = text.rfind('#ifdef UTF8', 0, start)
    if start < 0:
        start = text.index('long\nedit_insert_stream (')
    stream = text[start:text.index('\n#define TEMP_BUF_LEN')]
    start = text.index('int\nedit_insert_file (')
    insert = text[start:text.index('\n/* Open file', start)]
    return ADAPTER + '\n' + offset + '\n' + stream + insert + MAIN


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--cc', default='cc')
    a = ap.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    c = a.output / 'editor-io.c'
    c.write_text(generate(a.source))
    executable = a.output / 'editor-io'
    build = subprocess.run([a.cc, '-O2', '-g', '-Wall', str(c), '-o', str(executable)],
                           capture_output=True)
    (a.output / 'compile.log').write_bytes(build.stdout + build.stderr)
    build.check_returncode()
    tails = [b'\xd0', b'\xe2', b'\xe2\x82', b'\xf0', b'\xf0\x9f', b'\xf0\x9f\x98']
    fixtures = {f'tail-{n}-prefix-{p}': prefix + tail
                for n, tail in enumerate(tails)
                for p, prefix in enumerate([b'', 'Я\n'.encode(), b'A'*1023, b'A'*1024, b'A'*2047])}
    fixtures.update(empty=b'', valid='Яё😀'.encode(), newline=b'ABC\n',
                    invalid=b'A\xffB\x80C\xd0Z', nul=b'A\0B',
                    middle=b'A\xe2\x82Z\xf0\x9f\x98Z')
    results = []
    for name, data in fixtures.items():
        for mode in ['block', 'stream']:
            for action in ['insert', 'delete', 'noop']:
                ident = f'{name}-{mode}-{action}'
                d = a.output / ident
                d.mkdir()
                input_file, actual_file = d/'fixture.bin', d/'actual.bin'
                input_file.write_bytes(data)
                # Delete one internal character, not one byte of a valid sequence.
                expected = (b'X'+data if action == 'insert' else
                            data.decode('utf-8', 'surrogateescape')[1:].encode('utf-8', 'surrogateescape')
                            if action == 'delete' else data)
                (d/'expected.bin').write_bytes(expected)
                runs = []
                for cycle in range(2):
                    src = input_file if cycle == 0 else actual_file
                    # Opening output truncates only after loading the whole input.
                    p = subprocess.run([str(executable.resolve()), str(src.resolve()),
                                        str(actual_file.resolve()), mode, action if cycle == 0 else 'noop'],
                                       capture_output=True, timeout=10)
                    actual = actual_file.read_bytes() if actual_file.exists() else b''
                    runs.append(dict(exit=p.returncode, exact=actual == expected,
                                     probe=p.stderr.decode(), actual_hex=actual.hex()))
                results.append(dict(id=ident, passed=all(r['exit']==0 and r['exact'] for r in runs), runs=runs))
    report = dict(source_sha256=hashlib.sha256((a.source/'edit/edit.c').read_bytes()).hexdigest(),
                  cases=len(results), passed=sum(r['passed'] for r in results), results=results)
    (a.output/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(f"EOF regression: {report['passed']}/{report['cases']} PASS")
    return int(report['passed'] != report['cases'])


if __name__ == '__main__':
    sys.exit(main())