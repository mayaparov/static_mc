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

Disposable regular/hardlink/symlink save controls retain mode 0640 for the target
regular file and exit clean. Safe-save replaces the regular inode. A hardlink
alias retains old data, and saving the symlink path replaces that symlink with a
new regular file, leaving its old target unchanged. These are important existing
safe-save semantics, now exposed by the changed default: candidate 05 is not
approved as a transparent quick-save replacement. Review/owner policy remains
required at that stage; do not silently recommend it to workflows relying on link identity.

## 0015–0017 — Independent review follow-up

0015 asks before local safe/backup save replaces a symlink or hard-linked path.
Cancel is selected by default; it returns without writing. Explicit Replace
permits the documented separate-file semantics. Explicit quick-save remains
destructive on write errors; it is not advertised as transactional.

0016 reports unrepresentable UTF8 terminal input in an Input encoding dialog,
with no insertion, instead of silently ignoring it. This is qualified for a
single character and recovery to a representable character, not arbitrary
bulk-paste error recovery.

0017 encodes viewer Unicode scalars with the configured display codepage using
GLib g_convert. A paired control proved the old locale-based encoder failed for
KOI8-R display with CP1251 locale even though matching CP1251 worked.

Candidate07 SHA256:
`b39738b110c09aec1a48d9db1e8ea0e0c9aa010474d7c023772f196020398e7d`.
Six focused controls pass: hardlink/symlink Cancel/Replace, rejection+recovery,
configured-display mismatch, all exact and clean. Full latest regression and
independent review are separate gates, not implied by those six controls.

## Owner decision for candidate07

The owner explicitly accepted safe-save as the default, including replacement
of ordinary-file inodes, with default-Cancel confirmation before replacing a
stable local symlink/hardlink. This approves the policy, not the entire release.
Explicit quick-save retains its documented truncation risk. Concurrent path
replacement, all metadata preservation and power-loss durability are not
guaranteed. Remaining acceptance checklist gaps are not waived by this decision.

## 0018 — Nonmodal rejection preserves pasted suffix

The modal warning introduced by 0016 consumed representable bytes after a
rejected character in an actual clipboard paste: CP1251 `А界ёZ` lost `ёZ`.
0018 instead sets a per-editor sticky INPUT REJECTED status warning without
reading input. Only unrepresentable scalars are omitted; representable prefix,
suffix and newlines survive. This is explicitly partial insertion, not atomic
all-or-nothing paste. The warning remains through Save and resets on New/Load
or a new editor instance through the existing WEdit initialization/purge paths.

Candidate10 ELF SHA256:
`efcbf9225a59dec049eedfe3985cc3110b880e839cbc3f80bd99f62520ad75ce`.
Actual clipboard: eight exact+clean cases across xterm/Konsole. Repository
regression_rejected_input.py: fifteen queued-input/save/reopen cases across five
single-byte Cyrillic codepages. Warning lifecycle New/Load/reopen and width40
visibility passed;89 locale/charset text/exit controls and input/editing/display
regressions passed. Full independent review/deployment remain separate gates.

## 0019 — Configured editor display charset, not locale fallback

Review11's editor output concern was reproduced: UTF8 source, CP1251 effective
locale, KOI8-R configured display produced mojibake, while matching CP1251 worked.
The editor wide-output adapter still used wcrtomb(current locale); viewer0017
already used the configured display charset. 0019 converts wide output through
the configured single-byte display charset, retaining the UTF8 S-Lang fast path
and '?' for unrepresentable scalars. Arbitrary multibyte displays are not claimed.

Candidate11 targeted controls: eight source/display combinations visible and
byte-exact, plus one unrepresentable scalar placeholder with bytes preserved;
all exits clean. Persistent regression_editor_display.py covers the eight pairs.
Candidate11 SHA256:
`b0eda4604c80357812c9bd96b51e567b4004ce2fd21764781a6f68ff67692461`.
Full qualification and independent review are separate gates, not inferred here.

## 0020–0021 — Unicode search and replacement

0020 repairs UTF16 search/replace dialog byte boundaries, replacement field
mapping and input ownership. 0021 decodes single-byte legacy markers during
Unicode search and maps replacements back without deleting text when a scalar
cannot be represented. The fixes and GPL notices are retained in `patches/`;
the imported `vendor/mc` tree already includes them. Installed-binary drivers:
`regression_utf16_dialogs.py` and `regression_unicode_search.py`.

## Git source distribution and toolchain lock

The default build no longer needs the supplier archive: `vendor/mc` contains
the complete 495-file patched source tree, byte-identical to the patched tree
used by the 2026-10-25 Debian documentation validation. A manifest checks every
file. Debian tools and static library package versions are mandatory via
`toolchain/debian13-amd64.lock`; libiconv remains checksum-pinned source download.
Local import checks: 14 unit tests, EOF 216/216, UTF16 337/337 and UTF8 codec
controls in C/C.UTF-8 passed. All 133 lock entries match the qualified VM.
The new Git-based build/install procedure still requires fresh-VM validation
after owner publication; historical build results do not imply that gate passed.
### Minimal build follow-up (2026-10-26)

Replaced Python build helpers with Bash/GNU base utilities, switched GLib
development dependency to libgio-2.0-dev, and reduced the lock from 133 to
99 entries. Full Perl and patch are no longer normal Git-build prerequisites.
Two static builds passed in an independent VM, including one after removing
Python interpreters. Final lock check and standalone Bash helper tests passed.
Expanded PTY regressions were not repeated for these binaries.
