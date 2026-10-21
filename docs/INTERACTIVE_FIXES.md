# Интерактивные исправления (2026-10-21)

Объект и static glibc contract не меняются; исходный архив неизменён.
Эти изменения не означают независимую приёмку всего MC.

**BLOCKED — НЕ ИСПОЛЬЗОВАТЬ ДЛЯ РЕАЛЬНЫХ ПРАВОК.** Fresh static с 0005
в настоящем SSH PTY на resize 120x30 → 40x12 → 160x45 → 120x30 завершился
с `malloc(): unaligned tcache chunk detected`, exit 134, без восстановления
terminal modes. Root cause повреждения heap пока не установлен. Есть риск
потери несохранённого буфера. Этот checkpoint — частичная реализация для
продолжения диагностики, НЕ READY FOR INDEPENDENT ACCEPTANCE.

## INPUT-01 — 0003

Терминальный ввод декодируется по display charset, независимо от document
charset. В UTF-8 terminal завершённый символ вставляется сразу; неполная
последовательность остаётся в bounded per-editor буфере, не вызывает чтения
или polling. Ошибочный prefix отбрасывается, текущий байт пробуется отдельно;
command key сбрасывает pending prefix и сохраняет своё назначение.

UTF-16 и UTF-8 документы используют scalars. Legacy модель сохраняется:
представимый символ переводится через bounded iconv в один byte, high bytes
вставляются как существующие binary escapes. Непредставимый символ не
подменяется точкой и не записывается в другой кодировке: ввод игнорируется.
Это ограничение интерфейса; сообщения об ошибке пока нет. Для non-UTF terminal
декодируется один NUL-terminated terminal byte, не память int-as-string.

## DISPLAY-01 / D01 — 0004

В обоих загрузчиках выбранный legacy charset означает независимые байты,
не UTF-8 locale stream. Иначе lead byte (например KOI8-R ё = A3 или А = E1)
может захватить LF/соседний байт в invalid escape или в случайный UTF-8 scalar.
ASCII/LF остаются ASCII/LF, high bytes — byte-preserving escapes.
Writer/BOM/malformed UTF-8/UTF-16 policy B01/B02 не меняется.

## RESIZE-01 и INTERRUPT-01 — 0005

Event loop ожидает input fd независимо от включённой мыши. Раньше `-d`
пропускал select и блокировал S-Lang read: SIGWINCH ждал клавиши, а SIGINT
мог завершить MC default action без cleanup. Теперь pselect с временной маской
SIGWINCH закрывает race между проверкой флага и ожиданием. Handler записывает
только volatile sig_atomic_t; screen/subshell операции выполняются event loop.
Существующая interrupt policy не заменена: idle unmodified editor может
штатно выйти, dialog отменяется, modified editor спрашивает о сохранении.
SIGKILL/power loss и общий application signal audit вне этого изменения.

## Проверка

Новые tests/regression_{input,display,resize,interrupt}.py запускают полный
установленный MC через отдельные PTY/HOME. Аргументы `--binary` и `--output`
(новый каталог) обязательны. pyte — разбор terminal protocol, не визуальная
приёмка renderer/font. Старые EOF/UTF16 adapter tests сохраняются; sanitizer
adapter не инструментирует всё приложение.

Отчёт разработчика и ограничения:
`/home/nonamed/diploma/reports/interactive-fixes/run-20261021-01/`.