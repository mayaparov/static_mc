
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

static const int BINARY_CHAR_OFFSET = 0xFFE00u;
#ifdef UTF8
/* Decode UTF-16 bytes without overwriting unread input.  Incomplete or
   unpaired units use the editor's existing byte-preserving escapes. */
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

struct edit_utf16_reader {
    unsigned char bytes[4];
    int count, first;
};

static void
edit_read_utf16 (WEdit *edit, struct edit_utf16_reader *r, int byte)
{
    unsigned int hi, lo;
    unsigned long wc;
    int used, i;

    if (byte >= 0)
	r->bytes[r->count++] = byte;
    while (r->count >= 2) {
	hi = glbl_cpsource_isUTF16BE ?
	    (r->bytes[0] << 8) | r->bytes[1] :
	    (r->bytes[1] << 8) | r->bytes[0];
	used = 2;
	wc = hi;
	if (hi >= 0xd800 && hi <= 0xdbff) {
	    if (r->count < 4 && byte >= 0)
		return;
	    lo = r->count == 4 ? (glbl_cpsource_isUTF16BE ?
		(r->bytes[2] << 8) | r->bytes[3] :
		(r->bytes[3] << 8) | r->bytes[2]) : 0;
	    if (lo >= 0xdc00 && lo <= 0xdfff) {
		wc = 0x10000 + ((hi - 0xd800) << 10) + lo - 0xdc00;
		used = 4;
	    }
	}
	if (wc >= 0xd800 && wc <= 0xdfff) {
	    for (i = 0; i < used; i++)
		edit_insert (edit, BINARY_CHAR_OFFSET + r->bytes[i]);
	} else if (!r->first || wc != 0xfeff)
	    edit_insert (edit, (mc_wchar_t) wc);
	r->first = 0;
	r->count -= used;
	memmove (r->bytes, r->bytes + used, r->count);
    }
    if (byte < 0) {
	for (i = 0; i < r->count; i++)
	    edit_insert (edit, BINARY_CHAR_OFFSET + r->bytes[i]);
	r->count = 0;
    }
}
#endif

long
edit_insert_stream (WEdit * edit, FILE * f)
{
    int c;
    long i = 0;
	int j;
#ifndef UTF8
    while ((c = fgetc (f)) != EOF) {
	edit_insert (edit, c);
	i++;
#else /* UTF8 */
    unsigned char buf[MB_LEN_MAX];
    int charpos = 0;
	mbstate_t mbs;

	if (glbl_cpsource_isUTF16BE || glbl_cpsource_isUTF16LE)
	{
		struct edit_utf16_reader reader = { { 0 }, 0, 1 };
		while ((c = fgetc (f)) != EOF)
		    edit_read_utf16 (edit, &reader, c);
		edit_read_utf16 (edit, &reader, -1);
	}
	else
	{

    while ((c = fgetc (f)) != EOF) {
	mc_wchar_t wc;
	int size;

#ifdef HAVE_CHARSET
        /* A legacy byte must not absorb the following LF as invalid UTF-8. */
        if (!glbl_cpsource_isUTF && glbl_cpsource >= 0) {
            edit_insert (edit, c < 128 ? c : BINARY_CHAR_OFFSET + c);
            i++;
            continue;
        }
#endif

	buf[charpos++] = c;

        memset (&mbs, 0, sizeof (mbs));
	#ifdef HAVE_CHARSET
        if (glbl_cpsource_isUTF)
            size = edit_decode_utf8 (&wc, buf, charpos);
        else
#endif
        size = mbrtowc(&wc, (char *)buf, charpos, &mbs);

	if (size == -2)
	    continue; /* incomplete */

	else if (size >= 0) {
	    edit_insert (edit, wc);
	    i++;
	    charpos = 0;
	    continue;
	}
	else {

		/* invalid  */
#ifdef __STDC_ISO_10646__
		for (j=0; j < charpos; j++)
		    edit_insert (edit, BINARY_CHAR_OFFSET + (wchar_t)buf[j]);
#endif
		charpos = 0;
	}
#endif /* UTF8 */
    }

#ifdef UTF8
	for (j = 0; j < charpos; j++)
		edit_insert(edit, BINARY_CHAR_OFFSET + (wchar_t)buf[j]);
#endif
	}
    return i;
}

#ifdef UTF8
/* The editor stores Unicode scalars, not locale multibyte strings. */
int
edit_encode_utf16 (mc_wchar_t wc, char *buf, int big_endian)
{
    unsigned long c = (unsigned long) wc;
    unsigned int units[2];
    int i, count = 1;

#ifdef __STDC_ISO_10646__
    if (wc >= BINARY_CHAR_OFFSET && wc < BINARY_CHAR_OFFSET + 256) {
	buf[0] = (char) (wc - BINARY_CHAR_OFFSET);
	return 1;
    }
#endif
    if (c > 0x10ffff || (c >= 0xd800 && c <= 0xdfff)) {
	errno = EILSEQ;
	return -1;
    }
    if (c >= 0x10000) {
	c -= 0x10000;
	units[0] = 0xd800 | (c >> 10);
	units[1] = 0xdc00 | (c & 0x3ff);
	count = 2;
    } else
	units[0] = c;
    for (i = 0; i < count; i++) {
	buf[2 * i + (big_endian ? 0 : 1)] = units[i] >> 8;
	buf[2 * i + (big_endian ? 1 : 0)] = units[i] & 0xff;
    }
    return count * 2;
}
#endif

long edit_write_stream (WEdit * edit, FILE * f)
{
    long i;
#ifndef UTF8
    for (i = 0; i < edit->last_byte; i++)
	if (fputc (edit_get_byte (edit, i), f) < 0)
	    break;
#else /* UTF8 */

    for (i = 0; i < edit->last_byte; i++) {
	wchar_t wc = edit_get_byte (edit, i);
	int res;
	char tmpbuf[MB_LEN_MAX];
        mbstate_t mbs;

        memset (&mbs, 0, sizeof (mbs));

#ifdef __STDC_ISO_10646__
	if (wc >= BINARY_CHAR_OFFSET && wc < (BINARY_CHAR_OFFSET + 256)) {
	    res = 1;
	    tmpbuf[0] = (char) (wc - BINARY_CHAR_OFFSET);
	} else
#endif


	if (glbl_cpsource_isUTF16BE || glbl_cpsource_isUTF16LE)
	    res = edit_encode_utf16 (wc, tmpbuf, glbl_cpsource_isUTF16BE);
#ifdef HAVE_CHARSET
        else if (glbl_cpsource_isUTF)
            res = edit_encode_utf8 (wc, tmpbuf);
#endif
	else {
	    size_t size = wcrtomb (tmpbuf, wc, &mbs);
	    res = size == (size_t) -1 ? -1 : (int) size;
	}
	if (res < 0)
	    break;
	if (res > 0) {
	    if (fwrite(tmpbuf, res, 1, f) != 1)
		break;
	}
    }
#endif /* UTF8 */
    return i;
}
int
edit_insert_file (WEdit *edit, const char *filename)
{
    char *p;
    if ((p = edit_get_filter (filename))) {
	FILE *f;
	long current = edit->curs1;
	f = (FILE *) popen (p, "r");
	if (f) {
	    edit_insert_stream (edit, f);
	    edit_cursor_move (edit, current - edit->curs1);
	    if (pclose (f) > 0) {
	        GString *errmsg = g_string_new (NULL);
		/*!!!Alex Aspid 2022-10-28 g_string_sprintf*/g_string_printf (errmsg, _(" Error reading from pipe: %s "), p);
		edit_error_dialog (_("Error"), errmsg->str);
		g_string_free (errmsg, TRUE);
		g_free (p);
		return 0;
	    }
	} else {
	    GString *errmsg = g_string_new (NULL);
	    /*!!!Alex Aspid 2022-10-28 g_string_sprintf*/g_string_printf (errmsg, _(" Cannot open pipe for reading: %s "), p);
	    edit_error_dialog (_("Error"), errmsg->str);
	    g_string_free (errmsg, TRUE);
	    g_free (p);
	    return 0;
	}
	g_free (p);
    } else {
	int i, file, blocklen;
	long current = edit->curs1;
	unsigned char *buf;
#ifdef UTF8
	mbstate_t mbs;
	int bufstart = 0;
	struct edit_utf16_reader reader = { { 0 }, 0, 1 };

	memset (&mbs, 0, sizeof (mbs));
#endif /* UTF8 */
	if ((file = mc_open (filename, O_RDONLY | O_BINARY)) == -1)
	    return 0;
	buf = g_malloc (TEMP_BUF_LEN);
#ifndef UTF8
	while ((blocklen = mc_read (file, (char *) buf, TEMP_BUF_LEN)) > 0) {
	    for (i = 0; i < blocklen; i++)
		edit_insert (edit, buf[i]);
#else /* UTF8 */
	while ((blocklen = mc_read (file, (char *) buf + bufstart, TEMP_BUF_LEN - bufstart)) > 0) {
	    blocklen += bufstart;
	    bufstart = 0;
		if (glbl_cpsource_isUTF16BE || glbl_cpsource_isUTF16LE)
		{
		    for (i = 0; i < blocklen; i++)
			edit_read_utf16 (edit, &reader, buf[i]);
		}
		else
		{
	    for (i = 0; i < blocklen; ) {
		mc_wchar_t wc;
#ifdef HAVE_CHARSET
                if (!glbl_cpsource_isUTF && glbl_cpsource >= 0) {
                    edit_insert (edit, buf[i] < 128 ? buf[i] :
                                 BINARY_CHAR_OFFSET + buf[i]);
                    i++;
                    continue;
                }
#endif
		size_t size;
#ifdef HAVE_CHARSET
                if (glbl_cpsource_isUTF)
                    size = edit_decode_utf8 (&wc, buf + i, blocklen - i);
                else
#endif
                size = mbrtowc(&wc, (char *)buf + i, blocklen - i, &mbs);
		if (size == (size_t) -2) { /*incomplete char*/
		    bufstart = blocklen - i;
		    memmove(buf, buf+i, bufstart);
		    i = blocklen;
		    memset (&mbs, 0, sizeof (mbs));
		}
		else if (size == (size_t) -1 || size == 0) {
#ifdef __STDC_ISO_10646__
		    edit_insert (edit, BINARY_CHAR_OFFSET + (mc_wchar_t)buf[i]);
#endif
		    memset (&mbs, 0, sizeof (mbs));
		    i++; /* skip broken char */
		}
		else {
		    edit_insert (edit, wc);
		    i+=size;
		}
	    }
		}
#endif /* UTF8 */
	}
#if defined(UTF8) && defined(__STDC_ISO_10646__)
	/* EOF cannot complete the pending multibyte character.  Keep its bytes
	   just like invalid bytes encountered in the middle of the file. */
	if (blocklen == 0) {
	    if (glbl_cpsource_isUTF16BE || glbl_cpsource_isUTF16LE)
		edit_read_utf16 (edit, &reader, -1);
	    else
		for (i = 0; i < bufstart; i++)
		    edit_insert (edit, BINARY_CHAR_OFFSET + (mc_wchar_t) buf[i]);
	}
#endif
	edit_cursor_move (edit, current - edit->curs1);
	g_free (buf);
	mc_close (file);
	if (blocklen)
	    return 0;
    }
    return 1;
}


static ssize_t regression_write(int, const void *, size_t);
#define mc_write regression_write
static size_t
wchar_write(int fd, mc_wchar_t *buf, size_t len)
{
    char *tmpbuf = g_malloc(len + MB_LEN_MAX);
    mbstate_t mbs;
    size_t i, outlen = 0, res;

    for (i = 0; i < len; i++) {
	if (outlen >= len) {
	    if (mc_write (fd, tmpbuf, outlen) != outlen)
		goto error;
	    outlen = 0;
	}
	if (glbl_cpsource_isUTF16BE || glbl_cpsource_isUTF16LE) {
	    int size = edit_encode_utf16 (buf[i], tmpbuf + outlen,
					  glbl_cpsource_isUTF16BE);
	    if (size < 0)
		goto error;
	    res = size;
	} else {
	    memset (&mbs, 0, sizeof (mbs));
#ifdef __STDC_ISO_10646__
	    if (buf[i] >= BINARY_CHAR_OFFSET && buf[i] < BINARY_CHAR_OFFSET + 256) {
		tmpbuf[outlen] = (char) (buf[i] - BINARY_CHAR_OFFSET);
		res = 1;
	    } else
#endif
        {
#ifdef HAVE_CHARSET
            if (glbl_cpsource_isUTF) {
                int size = edit_encode_utf8 (buf[i], tmpbuf + outlen);
                res = size < 0 ? (size_t) -1 : (size_t) size;
            } else
#endif
                res = wcrtomb (tmpbuf + outlen, buf[i], &mbs);
        }
	    if (res == (size_t) -1)
		goto error;
	}
	outlen += res;
    }
    if (mc_write (fd, tmpbuf, outlen) != outlen)
	goto error;
    g_free (tmpbuf);
    return len;

error:
    g_free (tmpbuf);
    return (size_t) -1;
}

static ssize_t regression_write(int fd, const void *p, size_t n) {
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
