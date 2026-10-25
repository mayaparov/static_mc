/* SPDX-License-Identifier: GPL-2.0-or-later
 * C multibyte entry points for UTF8 and single-byte locales, using static codecs.
 * Persistent state holds only a fragmented UTF8 scalar (at most four bytes).
 */
#include <errno.h>
#include <iconv.h>
#include <langinfo.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <wchar.h>

typedef struct { unsigned char bytes[4]; unsigned char count; } CodecState;
_Static_assert (sizeof (CodecState) <= sizeof (mbstate_t), "mbstate_t too small");

static size_t
decode (wchar_t *wc, const char *input, size_t length, mbstate_t *state)
{
    static _Thread_local mbstate_t internal;
    CodecState pending = {{0}, 0};
    char output[sizeof (wchar_t)];
    char *in, *out = output;
    size_t available, room = sizeof (output), needed = 1, copied;
    iconv_t cd;
    const char *encoding = nl_langinfo (CODESET);
    if (state == NULL)
        state = &internal;
    if (input == NULL) {
        memset (state, 0, sizeof (*state));
        return 0;
    }
    if (length == 0)
        return (size_t) -2;
    memcpy (&pending, state, sizeof (pending));
    if (pending.count > 3) {
        errno = EILSEQ;
        return (size_t) -1;
    }
    if (strcmp (encoding, "UTF-8") == 0 || strcmp (encoding, "UTF8") == 0) {
        unsigned char first = pending.count ? pending.bytes[0] : (unsigned char) input[0];
        if (first < 0x80) needed = 1;
        else if (first >= 0xc2 && first <= 0xdf) needed = 2;
        else if (first >= 0xe0 && first <= 0xef) needed = 3;
        else if (first >= 0xf0 && first <= 0xf4) needed = 4;
        else {
            memset (state, 0, sizeof (*state));
            errno = EILSEQ;
            return (size_t) -1;
        }
    }
    copied = needed - pending.count;
    if (copied > length) copied = length;
    memcpy (pending.bytes + pending.count, input, copied);
    pending.count += copied;
    /* Reject malformed available continuation bytes immediately. */
    if (needed > 1) {
        size_t i;
        for (i = 1; i < pending.count; i++)
            if ((pending.bytes[i] & 0xc0) != 0x80) {
                memset (state, 0, sizeof (*state));
                errno = EILSEQ;
                return (size_t) -1;
            }
    }
    if (pending.count < needed) {
        memset (state, 0, sizeof (*state));
        memcpy (state, &pending, sizeof (pending));
        return (size_t) -2;
    }
    in = (char *) pending.bytes;
    available = needed;
    cd = libiconv_open ("WCHAR_T", encoding);
    if (cd == (iconv_t) -1) return (size_t) -1;
    if (libiconv (cd, &in, &available, &out, &room) == (size_t) -1 || available || room) {
        libiconv_close (cd);
        memset (state, 0, sizeof (*state));
        errno = EILSEQ;
        return (size_t) -1;
    }
    libiconv_close (cd);
    memset (state, 0, sizeof (*state));
    if (wc != NULL) memcpy (wc, output, sizeof (*wc));
    {
        wchar_t value;
        memcpy (&value, output, sizeof (value));
        return value == 0 ? 0 : copied;
    }
}

size_t __wrap_mbrtowc (wchar_t *wc, const char *s, size_t n, mbstate_t *state)
{ return decode (wc, s, n, state); }
size_t __wrap_mbrlen (const char *s, size_t n, mbstate_t *state)
{ return decode (NULL, s, n, state); }

size_t __wrap_wcrtomb (char *s, wchar_t wc, mbstate_t *state)
{
    char buffer[MB_LEN_MAX], *out = s != NULL ? s : buffer;
    char *in = (char *) &wc;
    size_t left = sizeof (wc), room = MB_LEN_MAX, result;
    iconv_t cd;
    if (state != NULL) memset (state, 0, sizeof (*state));
    if (s == NULL) wc = 0;
    cd = libiconv_open (nl_langinfo (CODESET), "WCHAR_T");
    if (cd == (iconv_t) -1) return (size_t) -1;
    result = libiconv (cd, &in, &left, &out, &room);
    libiconv_close (cd);
    return result == (size_t) -1 ? result : MB_LEN_MAX - room;
}

size_t __wrap_mbsrtowcs (wchar_t *dst, const char **src, size_t n, mbstate_t *state)
{
    const char *p = *src;
    mbstate_t local = {0};
    size_t count = 0;
    if (state != NULL) local = *state;
    while (dst == NULL || count < n) {
        wchar_t wc;
        size_t used = decode (&wc, p, strlen (p) + 1, &local);
        if (used == (size_t) -1 || used == (size_t) -2) {
            if (dst != NULL) { *src = p; if (state) *state = local; }
            errno = EILSEQ;
            return (size_t) -1;
        }
        if (dst != NULL) dst[count] = wc;
        if (used == 0) {
            if (dst != NULL) { *src = NULL; if (state) *state = local; }
            return count;
        }
        p += used;
        count++;
    }
    *src = p;
    if (state) *state = local;
    return count;
}

size_t __wrap_wcsrtombs (char *dst, const wchar_t **src, size_t n, mbstate_t *state)
{
    const wchar_t *p = *src;
    size_t count = 0;
    while (1) {
        char buffer[MB_LEN_MAX];
        size_t used = __wrap_wcrtomb (buffer, *p, NULL);
        if (used == (size_t) -1) { if (dst) *src = p; return used; }
        if (dst && used > n - count) break;
        if (dst) memcpy (dst + count, buffer, used);
        if (*p == 0) {
            if (dst) *src = NULL;
            if (state) memset (state, 0, sizeof (*state));
            return count;
        }
        count += used;
        p++;
    }
    *src = p;
    return count;
}

size_t __wrap_mbstowcs (wchar_t *dst, const char *src, size_t n)
{ mbstate_t state = {0}; return __wrap_mbsrtowcs (dst, &src, n, &state); }
size_t __wrap_wcstombs (char *dst, const wchar_t *src, size_t n)
{ mbstate_t state = {0}; return __wrap_wcsrtombs (dst, &src, n, &state); }
wint_t __wrap_btowc (int c)
{
    char byte = (char) c;
    wchar_t wc;
    mbstate_t state = {0};
    size_t n;
    if (c == EOF) return WEOF;
    n = decode (&wc, &byte, 1, &state);
    return n == (size_t) -1 || n == (size_t) -2 ? WEOF : (wint_t) wc;
}

/* glibc formatted output uses internal names for %lc/%ls conversions. */
size_t __wrap___mbrtowc (wchar_t *wc, const char *s, size_t n, mbstate_t *state)
{ return __wrap_mbrtowc (wc, s, n, state); }
size_t __wrap___wcrtomb (char *s, wchar_t wc, mbstate_t *state)
{ return __wrap_wcrtomb (s, wc, state); }
size_t __wrap___mbsrtowcs (wchar_t *s, const char **p, size_t n, mbstate_t *state)
{ return __wrap_mbsrtowcs (s, p, n, state); }
size_t __wrap___wcsrtombs (char *s, const wchar_t **p, size_t n, mbstate_t *state)
{ return __wrap_wcsrtombs (s, p, n, state); }
wint_t __wrap___btowc (int c)
{ return __wrap_btowc (c); }