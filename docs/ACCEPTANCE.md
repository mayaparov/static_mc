# Передача на независимую приёмку

Основной продукт — **patched static glibc MC** из проверенного архива.
Dynamic-сборка — необязательный контроль, не замена продукта. Приёмка должна
фиксировать точный commit, patch hashes и SHA256 **своего** итогового ELF.
Ранее полученные ELF hashes из VALIDATION.md не обещают побайтного совпадения
при других prefix/debug paths или пакетах. До завершения отдельной приёмки
описанные ниже команды являются рецептом, а не новым результатом тестировщика.

Документационная доработка после `8ca39b5` не меняет исполняемый код, тестовые
drivers, patch series или исходный архив. Точный commit кандидата и результаты
быстрых проверок передаются отдельно после коммита, чтобы не создавать
самоссылочный commit hash в этом файле.

## Входы и SHA256

| Вход | SHA256 |
|---|---|
| mc-4.6.4-utf16-2.tar.gz | `6c5b3d57953e88702c1147907c26d312fa67b4f5ec82a0b45fda69b636ac4ce6` |
| patches/series | `e573b61da02f9b5c83349f6b07e18ff3d2c4202994833b8f39478068b0f8ba04` |
| patches/0001-preserve-incomplete-multibyte-at-eof.patch | `b8cd92c67250b6b9bfbe4f0fa4059065e5c1175eb3d149f85b9d2863f7fb97af` |
| patches/0002-correct-utf16-editor-io.patch | `75c11ce77539d03fc5c6908784bb766684166fa642cfe168345d7656e84df9b5` |

Внешний тестировщик не включён в Git и не изменён. Использовавшаяся версия
`/home/nonamed/mc_tests/check_mc_unicode.py`:
`77efa9a7961cbfbe15612f9c624625a83a935727880bb173732894e2dc2e41b1`.
Проверить фактические входы перед запуском, не только имя файла.

## Fresh static build и baseline

Команды для подготовленной Debian 13 amd64, обычный пользователь. Абсолютные
пути ниже относятся к рабочей области; при переносе задайте свои. Все output
каталоги должны отсутствовать, старые результаты не удалять/перезаписывать.
Зависимости — [BUILD.md](BUILD.md), включая `patch`. Если они ещё не установлены,
добавьте `--install-deps` только внутри своей build VM; не обходите host sudo.

```sh
REPO=/home/nonamed/diploma/static_mc
ARCHIVE=/home/nonamed/Downloads/mc-4.6.4-utf16-2.tar.gz
STATIC="$HOME/mc-accept-static-new"
BASELINE="$HOME/mc-accept-baseline-new"

git -C "$REPO" rev-parse HEAD
git -C "$REPO" status --porcelain=v1
sha256sum "$ARCHIVE" "$REPO/patches/series" "$REPO"/patches/*.patch
bash "$REPO/build-static-mc.sh" --source-archive "$ARCHIVE" \
  --work-dir "$STATIC" --patch-mode patched --linkage static --jobs 2
bash "$REPO/build-static-mc.sh" --source-archive "$ARCHIVE" \
  --work-dir "$BASELINE" --patch-mode unpatched --linkage static --jobs 2
sha256sum "$STATIC/install/bin/mc" "$BASELINE/install/bin/mc"
```

Не перемещать installed prefix и не проверять detached binary. Сохранить
logs/patches.sha256, source-before/source-patched/source-after.sha256 (исторические сборки: .json),
configure/build/install logs, config.h/config.log и verification. В unpatched
logs/patches.sha256 содержит только series hash, не hashes применённых патчей.
Static verifier обязан пройти; dynamic с INTERP не удовлетворяет этому условию.

При необходимости отдельно собрать контроль в **ещё один** новый work-dir:

```sh
bash "$REPO/build-static-mc.sh" --source-archive "$ARCHIVE" \
  --work-dir "$HOME/mc-accept-dynamic-new" --patch-mode patched --linkage dynamic
```

## Минимальные B01/B02 на реальном installed ELF

Нужны PTY, C.UTF-8, xterm terminfo, полный prefix и Python с pyte. Следующая
команда использует неизменённый внешний тестировщик с BOM-aware оракулом:
F16 (B02), Q-UTF-16LE/BE (B01) и Q-UTF-8 как положительный контроль.
Каждый случай выполняется дважды с новым HOME. На хосте подготовленный pyte
доступен через PYTHONPATH; в Debian-госте можно использовать python3-pyte,
тогда уберите этот PYTHONPATH и передайте фактический путь к тестировщику.

```sh
TESTER=/home/nonamed/mc_tests/check_mc_unicode.py
PYTHONPATH=/home/nonamed/mc_tests/validation/python-deps \
python3 "$TESTER" "$STATIC/install/bin/mc" --only Q-UTF,F16 --repeat 2 \
  --json --evidence "$HOME/mc-accept-min-patched-new" \
  > "$HOME/mc-accept-min-patched-new.json"
PYTHONPATH=/home/nonamed/mc_tests/validation/python-deps \
python3 "$TESTER" "$BASELINE/install/bin/mc" --only Q-UTF,F16 --repeat 2 \
  --json --evidence "$HOME/mc-accept-min-baseline-new" \
  > "$HOME/mc-accept-min-baseline-new.json"
```

На patched ожидаются 4 PASS; baseline должен воспроизвести 3 FAIL с exit 1
тестировщика и PASS UTF8-контроля. Проверить result JSON, events, saved bytes
и штатный выход MC: timeout/forced/BLOCKED не свидетельствуют об исправлении.
B01: fixture `Я\n`, Ctrl-T e (LE)/d (BE) **без Enter**, без ввода текста,
F2, подтверждение только при диалоге, F10. Expected — полный исходный текст
в выбранном endian; один начальный BOM допустим. B02: `d0 af 0a d0`, X в
начало, F2/F10, expected `58 d0 af 0a d0` без потери хвоста.

## Узкие регрессии production-функций

```sh
python3 "$REPO/tests/regression_eof.py" \
  --source "$STATIC/source/mc-4.6.4-utf16-1" --output "$HOME/mc-accept-eof-new"
python3 "$REPO/tests/regression_utf16.py" \
  --source "$STATIC/source/mc-4.6.4-utf16-1" --output "$HOME/mc-accept-utf16-new"
python3 "$REPO/tests/regression_utf16.py" \
  --source "$STATIC/source/mc-4.6.4-utf16-1" --output "$HOME/mc-accept-asan-new" --sanitize
```

Ожидаются 216/216, 337/337, 337/337 соответственно. Это **новые ожидаемые
результаты приёмки**, не атрибуция старых прогонов. Для отрицательного контроля
повторить без sanitizers на `$BASELINE/source/mc-4.6.4-utf16-1`, с другими
новыми output: baseline обязан дать ненулевой exit и известные несовпадения.

Адаптеры WEdit/VFS и тестовый TEMP_BUF_LEN не являются полным приложением.
ASan/UBSan охватывает только извлечённые функции, не полный MC/GLib/S-Lang/glibc
или static ELF. Short-write тест проверяет возврат ошибки wchar_write, не
атомарность/сохранность оригинала при disk-full/EIO/EINTR или все save modes.
Происхождение сохранённых 337 extended / 208 sanitizer разработчика и
отдельных 337 sanitizer оркестратора — [VALIDATION.md](VALIDATION.md).

## Широкая матрица и оставшиеся ограничения

```sh
PYTHONPATH=/home/nonamed/mc_tests/validation/python-deps \
python3 "$TESTER" "$STATIC/install/bin/mc" --repeat 2 --json \
  --evidence "$HOME/mc-accept-full-new" > "$HOME/mc-accept-full-new.json"
```

Для сравнения с dynamic допускается добавить `--dynamic` с полным путём к
контрольному installed binary. Сопоставлять ID **и binary SHA256**, не только
позиционные labels static/dynamic. Доступность locale проверять фактически.

Ранее на двух сборках: 350 PASS / 24 FAIL / 116 OBSERVED / 14 BLOCKED, из 504
build-сценариев. Все 24 FAIL — прежние D01 (22 M + 2 A), при exact saved bytes;
это 12 ID на каждой сборке, не 24 ожидаемых FAIL для одного static ELF.
Новые FAIL/ERROR/UNSTABLE и изменение доступности locale нужно разбирать,
недоступное не объявлять PASS. Для D01 GUI direct UTF8 control не прошёл;
код D01 не исправлялся. Не заявлены full Unicode/CJK/grapheme/legacy typed-input.
Сохраняются BOM normalization, reserved binary escapes 0xFFE00..0xFFEFF,
неатомарный quick-save и runtime-зависимости locale/NSS/handlers.

Предыдущие доказательства (локальные, не опубликованы):
`/home/nonamed/diploma/reports/unicode-fixes/run-20261018-01/`;
независимое ревью:
`/home/nonamed/diploma/reports/unicode-fixes/orchestrator-review-20261018/REVIEW.md`.