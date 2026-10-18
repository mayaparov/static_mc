#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""UTF-16 source I/O regression; uses the real functions, not reimplementations.

Generated C contains GPL-2.0-or-later MC source. No external harness is imported.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from regression_eof import generate


MAIN = r'''
static ssize_t regression_write(int fd, const void *p, size_t n) {
 if (getenv("MC_REGRESSION_SHORT_WRITE") && n) return n-1;
 return write(fd,p,n);
}
int main(int argc, char **argv) {
 WEdit e = {0}; FILE *f; long n; int fd;
 if (!setlocale(LC_ALL, "C.UTF-8")) return 77;
 glbl_cpsource_isUTF16BE = argv[3][0] == 'b';
 glbl_cpsource_isUTF16LE = !glbl_cpsource_isUTF16BE;
 if (argv[4][0] == 's') {
  f = fopen(argv[1], "rb"); if (!f) return 2;
  edit_insert_stream(&e, f); fclose(f);
 } else if (!edit_insert_file(&e, argv[1])) return 3;
 fprintf(stderr,"loaded=%ld\n",e.last_byte);
 if (argv[5][0] == 's') {
  f = fopen(argv[2], "wb"); if (!f) return 4;
  n = edit_write_stream(&e, f);
  if (fclose(f) || n != e.last_byte) return 5;
 } else {
  fd = open(argv[2], O_WRONLY|O_CREAT|O_TRUNC,0600); if(fd<0) return 6;
  /* Exercise tiny/full chunks and zero length, like the two editor buffers. */
  n = 0;
  while(n<e.last_byte) {
   size_t chunk = argv[5][0] == 'f' ? 65536 : 31;
   size_t len = e.last_byte-n > chunk ? chunk : e.last_byte-n;
   if(wchar_write(fd,e.data+n,len)!=len) return 7;
   n += len;
  }
  if(wchar_write(fd,e.data,0)!=0 || close(fd)) return 8;
 }
 return 0;
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--sanitize', action='store_true')
    a = ap.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    text = generate(a.source)
    text = text[:text.index('int main(int argc')]
    commands = (a.source/'edit/editcmd.c').read_text()
    start = commands.index('static size_t\nwchar_write(')
    writer = commands[start:commands.index('\n#endif /* UTF8 */', start)]
    # The baseline writer calls the original charset conversion helpers. Link
    # real charsets.c below, with globals initialized to the supplied menu IDs.
    charsets = (a.source/'src/charsets.c').read_text()
    if 'convert_from_input_c' in writer:
        start = charsets.index('int convert_from_input_c (')
        end = charsets.index('\n/* --------------------------------------------------------------------------- */', start)
        conv = charsets[start:end]
        start = charsets.index('char *from_cp1_to_cp2(int _cp1,int _cp2, char *c){')
        end = charsets.index('\nint from_cp_to_UTC4INTERNAL', start)
        convert = charsets[start:end]
        start = charsets.index('int checkIfCodepageUTF(int _cp, char* utf_name_upper, char* utf_name_lower, int len){')
        end = charsets.index('\nchar *from_UTC4INTERNAL_to_cp', start)
        check = charsets[start:end]
        text += r'''
#include <iconv.h>
struct cp {char *id;} codepages[]={{"UTF-8"},{"UTF-16LE"},{"UTF-16BE"}};
int n_codepages=3, glbl_cpdisplay=0, glbl_cpsource=1, glbl_cpdisplay_isUTF=1;
#define g_strdup strdup
char *from_cp1_to_cp2(int,int,char*);
'''+check+convert+conv
        # Keep the test adapter menu ID in sync with the requested endian.
        main = MAIN.replace('glbl_cpsource_isUTF16LE = !glbl_cpsource_isUTF16BE;',
                            'glbl_cpsource_isUTF16LE = !glbl_cpsource_isUTF16BE; glbl_cpsource=glbl_cpsource_isUTF16BE ? 2 : 1;')
    else:
        main = MAIN
    text += '\nstatic ssize_t regression_write(int, const void *, size_t);\n#define mc_write regression_write\n' + writer + main
    c = a.output/'editor-utf16.c'
    c.write_text(text)
    exe = a.output/'editor-utf16'
    flags = ['-fsanitize=address,undefined', '-fno-omit-frame-pointer'] if a.sanitize else []
    p = subprocess.run(['cc','-g','-O2',*flags,str(c),'-o',str(exe)],capture_output=True)
    (a.output/'compile.log').write_bytes(p.stdout+p.stderr)
    p.check_returncode()
    upper='АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ'
    texts = dict(empty='', single='Я', newline='Я\n', alphabet=upper+'\n'+upper.lower()+'\n',
                 mixed='ASCII Ёя 123\n', nul='Я\0ё\n', supplementary='Я😀𝄞ё\n',
                 boundary='A'*511+'😀ё\n'+'B'*513, non_surrogate='\ud000\ue000\uf800',
                 editor_boundary='Я'*65535+'😀ё\n')
    results=[]
    for endian, encoding, bom in [('le','utf-16le',b'\xff\xfe'),('be','utf-16be',b'\xfe\xff')]:
        fixtures={name:text.encode(encoding) for name,text in texts.items()}
        fixtures.update(high=b'\x00\xd8' if endian=='le' else b'\xd8\x00',
                        low=b'\x00\xdc' if endian=='le' else b'\xdc\x00', odd=b'A')
        fixtures['unpaired-middle']=fixtures['high']+'Я'.encode(encoding)+fixtures['low']
        for name,data in fixtures.items():
            for has_bom in [False,True]:
                for reader in ['stream','block']:
                    for writer_mode in ['stream','block','full']:
                        ident=f'{endian}-{name}-bom{int(has_bom)}-{reader}-{writer_mode}'
                        d=a.output/ident;d.mkdir(); inp=d/'fixture.bin';out=d/'actual.bin'
                        inp.write_bytes((bom if has_bom else b'')+data)
                        (d/'expected.bin').write_bytes(data)
                        runs=[]
                        for cycle in range(2):
                            p=subprocess.run([str(exe.resolve()),str((inp if cycle==0 else out).resolve()),
                                              str(out.resolve()),endian,reader,writer_mode],capture_output=True,timeout=5)
                            actual=out.read_bytes() if out.exists() else b''
                            runs.append(dict(exit=p.returncode,exact=actual==data,probe=p.stderr.decode(errors='backslashreplace'),
                                             actual_hex=actual.hex()))
                        results.append(dict(id=ident,passed=all(r['exit']==0 and r['exact'] for r in runs),runs=runs))
    import os
    d = a.output/'short-write';d.mkdir()
    (d/'fixture.bin').write_bytes('Я'.encode('utf-16le'))
    p=subprocess.run([str(exe.resolve()),str((d/'fixture.bin').resolve()),str((d/'actual.bin').resolve()),
                      'le','stream','block'],env=dict(os.environ,MC_REGRESSION_SHORT_WRITE='1'),capture_output=True)
    results.append(dict(id='short-write-is-error',passed=p.returncode==7,exit=p.returncode))
    report=dict(cases=len(results),passed=sum(r['passed'] for r in results),results=results,
                source_sha256=hashlib.sha256((a.source/'edit/edit.c').read_bytes()).hexdigest())
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(f"UTF16 regression: {report['passed']}/{report['cases']} PASS")
    return int(report['cases']!=report['passed'])


if __name__=='__main__':
    sys.exit(main())