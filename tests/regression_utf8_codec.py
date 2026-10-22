#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compile actual document UTF8 helpers; test them independently of locale."""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    text = (args.source / 'edit/edit.c').read_text()
    start = text.index('/* Document UTF-8 decoding')
    helpers = text[start:text.index('struct edit_utf16_reader', start)]
    program = r'''#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
#include <locale.h>
#include <errno.h>
#include <string.h>
typedef wchar_t mc_wchar_t;
''' + helpers + r'''
int main(void) {
    unsigned long values[] = {0, 1, 127, 128, 255, 0x401, 0x451, 0x7ff,
        0x800, 0xd7ff, 0xe000, 0xffff, 0x10000, 0x1f600, 0x10ffff};
    const unsigned char *invalid[] = {
        (const unsigned char *) "\xc0\x80", (const unsigned char *) "\xed\xa0\x80",
        (const unsigned char *) "\xf4\x90\x80\x80", (const unsigned char *) "\x80",
        (const unsigned char *) "\xe2X", (const unsigned char *) "\xf5\x80\x80\x80"};
    if (!setlocale(LC_ALL, "")) return 77;
    for (size_t i=0;i<sizeof(values)/sizeof(values[0]);i++) {
        char bytes[4]; wchar_t result = -1;
        int n=edit_encode_utf8(values[i],bytes);
        if (n<1 || n>4) return 1;
        size_t used=edit_decode_utf8(&result,(unsigned char *)bytes,n);
        if (result!=values[i] || used!=(values[i] ? (size_t)n : 0)) return 2;
        for (int k=1;k<n;k++)
            if(edit_decode_utf8(&result,(unsigned char *)bytes,k)!=(size_t)-2) return 3;
    }
    for(size_t i=0;i<sizeof(invalid)/sizeof(invalid[0]);i++) {
        wchar_t result;
        if(edit_decode_utf8(&result,invalid[i],strlen((char *)invalid[i]))!=(size_t)-1) return 4;
    }
    char bytes[4];
    if(edit_encode_utf8(0xd800,bytes)!=-1 || edit_encode_utf8(0x110000,bytes)!=-1) return 5;
    puts("PASS"); return 0;
}
'''
    # Python raw string above deliberately retains C escapes, not literal UTF8.
    program = program.replace('\\\\x', '\\x')
    source = args.output / 'codec.c'
    source.write_text(program)
    binary = args.output / 'codec'
    build = subprocess.run(['cc', '-Wall', '-Wextra', '-Werror', '-Wno-sign-compare',
                            '-O2', '-fsanitize=undefined', str(source), '-o', str(binary)],
                           capture_output=True)
    (args.output / 'compile.log').write_bytes(build.stdout + build.stderr)
    build.check_returncode()
    import os
    results = []
    for locale in ['C', 'C.UTF-8']:
        run = subprocess.run([str(binary)], env=dict(os.environ, LC_ALL=locale), capture_output=True)
        results.append(dict(locale=locale, exit=run.returncode,
                            stdout=run.stdout.decode(), stderr=run.stderr.decode()))
    (args.output / 'results.json').write_text(json.dumps(results, indent=2))
    print(json.dumps(results))
    raise SystemExit(any(r['exit'] for r in results))


if __name__ == '__main__':
    main()