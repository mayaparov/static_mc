/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <errno.h>
#include <locale.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

int main (void)
{
    mbstate_t state = {0};
    wchar_t wc, wide[8];
    char bytes[16];
    const char *input;
    const wchar_t *source;
    assert (setlocale (LC_ALL, "C.UTF-8") != NULL);
    assert (mbrtowc (&wc, "\xd0", 1, &state) == (size_t) -2);
    assert (mbrtowc (&wc, "\x81", 1, &state) == 1 && wc == 0x401);
    assert (mbsinit (&state));
    assert (mbrtowc (&wc, "", 1, &state) == 0 && wc == 0);
    assert (mbrtowc (&wc, "\xff", 1, &state) == (size_t) -1 && errno == EILSEQ);
    assert (mbrtowc (&wc, "\xe2X", 2, &state) == (size_t) -1);
    assert (mbrtowc (&wc, "\xe0\x80\x80", 3, &state) == (size_t) -1);
    assert (mbrtowc (&wc, "\xed\xa0\x80", 3, &state) == (size_t) -1);
    assert (wcrtomb (bytes, 0x451, &state) == 2);
    assert (memcmp (bytes, "\xd1\x91", 2) == 0);
    input = "A\xd1\x91";
    assert (mbsrtowcs (NULL, &input, 0, &state) == 2);
    assert (input[0] == 'A');
    assert (mbsrtowcs (wide, &input, 1, &state) == 1 && input[0] == '\xd1');
    assert (mbsrtowcs (wide + 1, &input, 7, &state) == 1 && input == NULL);
    assert (wide[0] == 'A' && wide[1] == 0x451 && wide[2] == 0);
    source = wide;
    assert (wcsrtombs (NULL, &source, 0, &state) == 3 && source == wide);
    assert (wcsrtombs (bytes, &source, 2, &state) == 1 && source == wide + 1);
    assert (wcsrtombs (bytes + 1, &source, 8, &state) == 2 && source == NULL);
    assert (strcmp (bytes, "A\xd1\x91") == 0);
    assert (btowc (0xd1) == WEOF);
    assert (setlocale (LC_ALL, "ru_RU.CP1251") != NULL);
    assert (mbrtowc (&wc, "\xb8", 1, &state) == 1 && wc == 0x451);
    assert (wcrtomb (bytes, 0x401, &state) == 1 && (unsigned char) bytes[0] == 0xa8);
    assert (wcrtomb (bytes, 0x754c, &state) == (size_t) -1);
    assert (btowc (0xb8) == 0x451);
    puts ("PASS: fragmented UTF8, malformed, NUL, sizing, partial buffers, CP1251");
    return 0;
}