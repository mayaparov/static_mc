/* SPDX-License-Identifier: GPL-2.0-or-later
 * Route MC and prebuilt static GLib callers to built-in GNU libiconv codecs.
 * Never call __real_iconv: that would reintroduce glibc gconv module loading.
 */
#include <iconv.h>
#undef iconv_open
#undef iconv
#undef iconv_close

iconv_t __wrap_iconv_open (const char *to, const char *from)
{
    return libiconv_open (to, from);
}

size_t __wrap_iconv (iconv_t cd, char **in, size_t *in_left,
                    char **out, size_t *out_left)
{
    return libiconv (cd, in, in_left, out, out_left);
}

int __wrap_iconv_close (iconv_t cd)
{
    return libiconv_close (cd);
}