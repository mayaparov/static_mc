#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
#include <locale.h>
#include <errno.h>
#include <string.h>
typedef wchar_t mc_wchar_t;
/* Document UTF-8 decoding must not depend on the terminal's locale. */
static size_t
edit_decode_utf8 (mc_wchar_t *wc, const unsigned char *s, size_t n)
{
    unsigned long c, minimum;
    size_t count, i;
    if (n == 0)
        return (size_t) -2;
    c = s[0];
    if (c < 0x80) {
        *wc = c;
        return c == 0 ? 0 : 1;
    }
    if (c >= 0xc2 && c <= 0xdf) {
        count = 2; minimum = 0x80; c &= 0x1f;
    } else if (c >= 0xe0 && c <= 0xef) {
        count = 3; minimum = 0x800; c &= 0x0f;
    } else if (c >= 0xf0 && c <= 0xf4) {
        count = 4; minimum = 0x10000; c &= 7;
    } else
        return (size_t) -1;
    for (i = 1; i < count; i++) {
        if (i >= n)
            return (size_t) -2;
        if ((s[i] & 0xc0) != 0x80)
            return (size_t) -1;
        c = (c << 6) | (s[i] & 0x3f);
    }
    if (c < minimum || c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff))
        return (size_t) -1;
    *wc = c;
    return count;
}

int
edit_encode_utf8 (mc_wchar_t wc, char *buf)
{
    unsigned long c = (unsigned long) wc;
    if (c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff)) {
        errno = EILSEQ;
        return -1;
    }
    if (c < 0x80) {
        buf[0] = c;
        return 1;
    }
    if (c < 0x800) {
        buf[0] = 0xc0 | (c >> 6);
        buf[1] = 0x80 | (c & 0x3f);
        return 2;
    }
    if (c < 0x10000) {
        buf[0] = 0xe0 | (c >> 12);
        buf[1] = 0x80 | ((c >> 6) & 0x3f);
        buf[2] = 0x80 | (c & 0x3f);
        return 3;
    }
    buf[0] = 0xf0 | (c >> 18);
    buf[1] = 0x80 | ((c >> 12) & 0x3f);
    buf[2] = 0x80 | ((c >> 6) & 0x3f);
    buf[3] = 0x80 | (c & 0x3f);
    return 4;
}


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
