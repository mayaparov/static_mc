# Экспериментальная проверка

## Дополнение: Unicode data fixes, 2026-10-18

Ветка `fix/unicode-data-20261018`, исходный архив тот же. Подробности и политика:
[UNICODE_FIXES.md](UNICODE_FIXES.md). Новый writable overlay от выключенного
locale-01, Debian 13.7 amd64, 2 CPU/4 GiB; baseline prefix не заменялся.
Production static/dynamic собраны этим repo-скриптом из fresh extraction с
patch series; config.h идентичны, CFLAGS=-g -O2 -Wall. Static ELF/glibc verifier
и четыре UTF8 smoke (включая без системных .so) прошли.

SHA256 static: `87e1e7dd52164e925fe05c4c366cee1e441c798b441984ed769e48233e5d101b`.
SHA256 dynamic: `f13910ff61da55f376a408ff5902ca407c5b8cc67bce637f3368082f43331c2a`.

Внешний неизменённый тестировщик: 252 сценария на каждую сборку, repeat=2;
8 независимых shards, ID сопоставлены по реальным binary hashes.
Baseline: 328 PASS/46 FAIL/116 OBSERVED/14 BLOCKED; patched:
350 PASS/24 FAIL/116 OBSERVED/14 BLOCKED. 22 FAIL→PASS, новых регрессий нет,
ERROR/UNSTABLE нет. Оставшиеся FAIL — D01 (22 M + 2 A), exact saved bytes.
Недоступные GUI/VT/SSH/serial сценарии остались BLOCKED.

B01: оба endian × static/dynamic × два HOME воспроизведены до, семантически
исправны после (добавленный BOM не провал); GDB показал правильный internal
buffer и SIZE_MAX из wcrtomb до порчи. B02: хвост терялся в блочном loader EOF,
после патча сохраняется existing binary escapes. Узкие реальные C-I/O tests:
EOF baseline 129/216 → patched 216/216; extended UTF16 95/337 → 337/337.
Санитайзерные результаты необходимо учитывать отдельно:

* сохранённый extended отчёт разработчика: **337/337**,
  `/home/nonamed/diploma/reports/unicode-fixes/run-20261018-01/utf16-extended/report.json`;
* сохранённый sanitizer-прогон разработчика: **208/208**,
  `/home/nonamed/diploma/reports/unicode-fixes/run-20261018-01/utf16-sanitized/report.json`;
* независимый повтор оркестратора на ноутбуке: **337/337 с ASan/UBSan**,
  `/home/nonamed/diploma/reports/unicode-fixes/orchestrator-review-20261018/utf16-sanitized/report.json`.

Последнее число не приписывается прежнему гостевому прогону разработчика.
Drivers извлекают production-функции и используют адаптер WEdit/VFS и тестовый
TEMP_BUF_LEN. Sanitizers анализируют этот C-executable, не полный MC,
GLib/S-Lang/glibc или итоговый static ELF. Short-write тест проверяет возврат
ошибки wchar_write, не атомарность сохранения и не сохранность исходного файла
при disk-full/EIO/EINTR либо во всех save modes. 10 repo и 23 external
unit tests проходят. Unpatched-mode отдельно собран и повторяет три узких FAIL.

Полный локальный отчёт: `/home/nonamed/diploma/reports/unicode-fixes/run-20261018-01/`
(ROOT_CAUSE/CHANGES/REPRODUCE, CSV, guest-evidence.tar.gz). D01 сокращён до
KOI8 её / CP866 ёжзи; GUI direct UTF8 control не прошёл, поэтому его снимки
не доказывают renderer defect. D01 code не менялся, не объявлен исправленным.
Архив доказательств не включён в Git и не опубликован.

## Вход и окружение

Далее описаны **исторические unpatched опыты**, предшествующие Unicode fixes.
Их результаты не следует приписывать текущему patched-default скрипту.

Дата: 2026-10-18. Исходник и его SHA256 — [SOURCE_PROVENANCE](SOURCE_PROVENANCE.md).
Два независимых writable-диска QEMU/KVM от одного чистого Debian cloud base:
Debian 13.7 amd64, ядро 6.12.113+deb13-amd64, 2 vCPU, 4 ГиБ RAM, 20 ГиБ диск.
Нет общих каталогов, старых .o/.a/установленного MC. Зависимости из apt в госте.

* GCC 14.2.0-19, GNU ld 2.44, Make 4.4.1.
* libc6/libc6-dev 2.41-12+deb13u4.
* GLib dev 2.84.4-3~deb13u5, S-Lang dev 2.3.3-5+b2.

Образ Debian получен по HTTPS с cloud.debian.org, SHA512 совпал с манифестом.
Отдельные адреса подписи вернули 404: подпись образа не аутентифицирована.
Base SHA512:
`62aa92aeff32cbf3fe6c01f410fef4035b1603a512f073c9f8889072168de9e49fa361ba48621359fc7608ad91225e823ea233feb33f612eb39e50aaf21957fe`.
Это не герметичная сборка: apt repositories могут обновляться. Версии опыта
зафиксированы, но package snapshots/lockfile здесь не реализованы.

## Опыт 1: полный proof pack

Экспериментальный драйвер: configure/make -j2/install без патчей, PASS.
Существовавшие файлы исходника не изменены, появился только po/ru.gmo.
Новый Makefile libpopt сгенерирован для нового build/source.

Бинарник SHA256:
`0459aaa261312371fcaa67cb61fcbd846e044fb41560c49edd8b5a63c4bb8b24`.
Статичность: file; ldd код 1; readelf без INTERP/DYNAMIC/NEEDED.
glibc: nm/strings и контекст libc6-dev. 16 runtime-сценариев, 32 утверждения PASS.

Положительные: version/panels; viewer на госте и встроенный viewer в изоляции;
editor C.UTF-8 на госте и без системных shared libraries, точные байты записи;
subshell startup; xterm fallback без terminfo. Отрицательные контроли:
нет locale data / LANG=C — кириллица теряется; неизвестный TERM — код 1;
viewer defaults без shell/file — нет текста несмотря на код 0.
Пустые passwd/group + files systemd воспроизвели попытки NSS module open,
все неуспешны и нефатальны для панелей. Maps изолированных editor/viewer без .so.

## Опыт 2: публичные скрипты этого репозитория

Новый overlay от чистого base (не диск опыта 1). В guest переданы только
архив и инструменты этого репозитория, без .git и результатов старой сборки.
Выполнено исторической версией инструментов до patch-mode/linkage (состояние
сборочного скрипта в коммите `05d5737`, а не текущий patched-default):

```sh
./build-static-mc.sh --source-archive /home/builder/mc-4.6.4-utf16-2.tar.gz \
  --work-dir /home/builder/final-build --install-deps
```

Историческая команда выше приведена без изменения. Для аналогичного
**unpatched** повтора текущим скриптом (в новый каталог, не поверх final-build):

```sh
/home/nonamed/diploma/static_mc/build-static-mc.sh \
  --source-archive /home/nonamed/Downloads/mc-4.6.4-utf16-2.tar.gz \
  --work-dir "$HOME/mc-historical-unpatched-new" \
  --patch-mode unpatched --linkage static --install-deps
```

Это новый повтор рецепта, не утверждение, что старый опыт использовал новый
интерфейс или что новый ELF обязан совпасть побайтно с историческим.

Итог: build и verify exit 0, без патчей и ручного исправления ошибок.
Бинарник SHA256:
`0a956cd637fa60ae9e121e0d57bc9b1329ba4349f99838c0bb6b99da3a93edcf`.
Различие с опытом 1 ожидаемо при других путях/debug info; побайтная
воспроизводимость не заявляется. ELF/glibc проверки проходят.

7 быстрых unittest проверяют CLI/error handling, fixture и безопасную распаковку.
Отдельный smoke_utf8.py проверяет viewer/editor на госте и с bubblewrap:
текст, ввод, точные байты сохранения, exit и отсутствие принудительного завершения.
Результат второго smoke фиксируется в [validation-summary.json](validation-summary.json).
Второй короткий smoke не заменяет все 16 сценариев первого опыта.

При первом запуске нового smoke изолированные сценарии ошибочно помечались
forced: PTY уже закрылся, но monitor bubblewrap ещё не был reaped. Драйвер
исправлен явным wait(timeout=5), повторены все четыре сценария: exit 0,
forced=false, PASS. MC и рецепт сборки при этом не менялись; исходный
неуспешный тестовый прогон сохранён локально, а не выдан за успешный.

## Артефакты и пределы доказательства

В Git включена компактная сводка. Полные локальные логи, config.log,
package inventories, traces, PTY raw и экраны сохранены отдельно от Git;
в публичный исходный репозиторий не добавлены. Следующий запуск создаёт
свои logs/verification/smoke результаты. Публичного URL полного evidence archive
пока нет: не представляем краткую сводку как доступ ко всем сырым данным.

Оба опыта проверяют сборку с нуля предоставленной модификации, не pristine
upstream и не мировой приоритет. **В этих двух исторических опытах** не
проверялись UTF-16 (более поздняя проверка описана выше), весь VFS/сеть,
все операции editor/viewer, успешная NSS-загрузка, другие архитектуры/ядра,
переносимость locale data или одного бинарника без prefix.