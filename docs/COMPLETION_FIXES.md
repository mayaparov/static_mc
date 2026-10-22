# Completion candidate changes (not full acceptance)

## 0010 — Legacy editor display

The legacy loader preserves non-ASCII bytes as storage markers so they can be
saved exactly without swallowing line endings. The old renderer mistook native
legacy markers for Unicode scalars: native CP1251 and Latin1 displayed dots even
when saving preserved bytes. Decode a display-only copy using the selected
document codepage, then apply Unicode printability and terminal output. Storage
and serialization remain unchanged. Cast terminal output byte unsigned to avoid
sign extension in the S-Lang adapter.

Fresh static candidate SHA256:
`08f9f020ef9179b9d3f391b845e4fd9b83ce90e362c40499bc8dddf34afd4de1`.
Existing display/input/editing regressions exit 0. Native legacy/Western matrix
editor controls now contain expected lines; UTF8-locale controls preserved.
UTF8 documents in legacy locales and CP866 viewer output remain unresolved.
PTY models do not establish actual font rendering or release acceptance.

## 0011 — Menu hotkey marker

Replace overlapping g_strlcpy with memmove including the suffix NUL. Eight
extracted old/new controls give equal labels on the tested host; no historical
label corruption is claimed. This does not implement Unicode menu hotkeys.
This patch was not part of native-static-02; it requires a later fresh build.

Both changes authored by coordinator, not independent API developers. Evidence:
`/home/nonamed/diploma/reports/completion-20261022-01/`.

## 0012/0013 — Separate document codec from terminal locale

Editor UTF8 document load/save no longer relies on the locale mbrtowc/wcrtomb
codec. An explicit bounded decoder rejects overlong sequences, surrogates and
out-of-range scalars while existing byte-preserving escapes retain malformed
input; encoder handles valid Unicode scalars. Viewer decodes source text before
encoding for the legacy terminal, rather than converting individual UTF8 bytes.
This also permits printable CP866 bytes in the C1 numeric range.

Fresh combined candidate SHA256:
`7f8c4bbb4ae9495c219b8cc05c1611d7b3409c464d1a5569bf5dcd443a696a36`.
89/89 locale/charset matrix rows contain required text and clean exit; two
UTF16 no-BOM cases add established BOM, other bytes exact. The original frozen
OBSERVED labels remain unchanged. Existing display/input/editing regressions
exit0; codec boundaries/malformed input pass under UBSan in C and C.UTF8.
Full graphical, failure-path, clipping and delivery acceptance remains pending.

## 0014 — Safe save default and write-error checks

New HOME now defaults to safe save: write a temporary local file before rename.
Explicit existing `editor_option_save_mode=0` still requests legacy destructive
quick-save; this patch does not change its hard-link/inode semantics. UTF16 BOM
must write exactly two bytes, otherwise close and take the error path. Filter
exit failure from pclose is no longer ignored.

Candidate `58862d6c3f9e7ebe643ac95c05fe820b95c8997620b9fde27d974e113c5ee5ec`
passes a per-process EFBIG/short-write fault control: default and explicit safe
mode retain original 601 bytes, explicit quick truncates to 128, all exit clean
after cancelling error/retry. This is not proof of ENOSPC/EIO, fsync durability,
all VFS/filter failures, backup rename rollback, symlink or permission semantics.
No release acceptance yet. Candidate 04's GUI results are not automatically
transferred to this new executable; fresh regression is required.