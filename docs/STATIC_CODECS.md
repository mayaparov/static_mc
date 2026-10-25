# Static codecs and text runtime contract

The original -static glibc binary could still dlopen gconv CP1251/KOI8-R/IBM866
and then shared libc/loader. ELF headers alone did not establish text independence.

Static builds now require pinned GNU libiconv1.18 source, build libiconv.a with
extra encodings (including installed CP437/CP852), and link wrappers for iconv
open/convert/close. GNU ld --wrap also covers references inside system GLib.a,
not only MC compilation units. No LD_PRELOAD or shared libiconv is used.

Native single-byte terminal locales have a second route: C multibyte functions
and glibc regex's internal __btowc. wchar-wrap.c implements those entry points
with static codecs. The supported locale conversion contract is UTF8 (including
fragmented input) and single-byte locales. Stateful/multibyte legacy terminal
locales are not advertised. UTF16 is a document encoding, not terminal locale.
Source UTF8/UTF16/single-byte text remains handled by the existing document paths.

Dependencies still include runtime *data*: locale, terminfo, installed MC prefix,
NSS files, writable HOME/tmp. External helpers/subshell/archive programs have
their own dependencies. This is not a promise to run arbitrary shell commands
without a shell or to support all network/NSS backends without modules.

Validation must combine file/readelf/ldd with actual no-so filesystem controls,
strace after MC exec and /proc/PID/maps in ordinary environments. Include every
installed charset and native CP1251/KOI8-R/CP866 locales. A successful process
exit is insufficient: assert visible text and exact save/reopen bytes.

Patch0020 additionally fixes UTF16 search/replace dialog wire-byte truncation,
replacement field mapping, and input2/input3 ownership. Single-byte dialog paths
are preserved. `testing:tests/regression_utf16_dialogs.py` tests UTF16BE/LE and UTF8 control.

Patch0021 then decodes legacy buffer markers for Unicode search while preserving
one-character offsets, keeps dialog strings in terminal encoding, and maps
replacement scalars back to legacy markers. An unrepresentable replacement is
rejected before deleting source text. UTF16 is explicitly excluded from the
single-byte marker branch. `testing:tests/regression_unicode_search.py` covers non-ASCII
search/replacement, rather than relying only on ASCII search in legacy files.

## Licensing and rebuild materials

GNU libiconv library is LGPL2.1-or-later; its tools have separate GPL terms.
The build retains source and objects under the work directory. Delivery must
include source archive/checksum, upstream COPYING.LIB and corresponding source/
build/relink recipe, alongside MC source/patches and other dependencies' license
information. These C wrappers are GPL2.0-or-later, not covered by repository
Apache2 documentation/tooling license. Do not distribute a binary-only bundle
as though third-party licensing requirements disappeared with static linking.