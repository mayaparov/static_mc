# Исправления сохранности editor

Объект — архив из [SOURCE_PROVENANCE.md](SOURCE_PROVENANCE.md), не официальный
upstream. Его checksum не меняется.

## Сборка

Default: `--patch-mode patched --linkage static`. Режим `--patch-mode unpatched`
воспроизводит исходный baseline, `--linkage dynamic` собирает динамический
контроль. Default patched исключает известные дефекты из обычной сборки.
Каждому запуску нужен новый work-dir; полный installed prefix остаётся на месте.

После проверки архива выполняется fresh extraction. Порядок — patches/series;
dry-run с `--fuzz=0` отвергает offsets/fuzz/reversed/reapplication. SHA256 серии
и патчей — logs/patches.sha256; снимки source-before/source-patched/source-after
различают архив, патчи и генерацию make. Дополнительная зависимость — `patch`.

* 0001: pending multibyte bytes на EOF блочного загрузчика переходят в binary
  escapes; size_t ошибки сравниваются явно; перекрывающееся копирование — memmove.
* 0002: UTF-16 напрямую сериализуется из scalars без mbstate/int-as-string/iconv.
  Оба writer path используют один encoder. Reader не переписывает непрочитанный
  input; переносит code unit/surrogate pair через границу блока.

## Политика данных

File save добавляет один BOM, как историческая реализация. Reader пропускает
только начальный U+FEFF, чтобы save/reopen не накапливал BOM. Stream writer
(включая временный файл смены кодировки) не добавляет BOM.

Корректные surrogate pairs сохраняются. Unpaired units и нечётный хвост
сохраняются raw bytes через binary escapes, без U+FFFD. Внутренний surrogate
или scalar >0x10FFFF отвергается encoder с EILSEQ. Malformed UTF-8 сохраняется
по существующей byte-preserving политике, не объявляется корректным Unicode.
Диапазон 0xFFE00..0xFFEFF уже зарезервирован модификацией под binary escapes;
независимая поддержка настоящих scalars этого диапазона не обещается.

Conversion/short write возвращает ошибку. Исторический quick-save не является
транзакционным: ошибка записи может оставить частичный файл. Нужны копии/backup.

## Узкие тесты

```sh
python3 tests/regression_eof.py --source /absolute/source-root --output /absolute/NEW-eof
python3 tests/regression_utf16.py --source /absolute/source-root --output /absolute/NEW-utf16
python3 tests/regression_utf16.py --source /absolute/source-root --output /absolute/NEW-asan --sanitize
```

Drivers компилируют реальные C-функции с -O2, адаптируя только VFS/буфер.
Проверяют оба I/O пути, полные bytes, повторный load/save. Это не замена PTY MC.
ASan/UBSan executable — диагностический dynamic test, не итоговый static MC.
Внешний check_mc_unicode.py не копируется в Git и не меняется. Его можно вызвать
локально с installed MC, `--dynamic`, `--repeat 2`, `--json`, `--evidence NEW_DIR`.

## Лицензии и границы

Новые Python drivers/инструменты — Apache-2.0. MC patch hunks и извлечённый C —
GPL-2.0-or-later согласно edit/*.c/*.h и COPYING; корневой Apache LICENSE не
перелицензирует MC. Архив, VM, ключи, ELF и raw evidence не коммитятся.

Runtime locale/NSS/handlers и отсутствие гарантии одиночного relocatable binary
см. RUNTIME_REQUIREMENTS.md. D01 legacy editor model mismatch не исправляется
этими патчами и не скрывается как PASS.