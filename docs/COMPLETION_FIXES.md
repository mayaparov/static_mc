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