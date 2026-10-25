# static_mc

Автоматизированная полностью статическая сборка **предоставленной модификации
Midnight Commander `mc-4.6.4-utf16-2` на glibc**, проверенная в Debian 13 amd64.
Это не заявление о существовании официального upstream-релиза 4.6.4,
мировом приоритете или отсутствии любых runtime-зависимостей.

## Быстрый старт

Исправленные исходники MC включены в `vendor/mc`; внешний архив MC не нужен.
По умолчанию используются уже применённые исправления UTF-16/неполного UTF-8.
Defaults: `--patch-mode patched --linkage static`. Основной продукт — static
glibc MC; dynamic служит только вспомогательным контролем/диагностикой.
Исторический baseline требует исходного архива и `--patch-mode unpatched`;
dynamic-контроль: `--linkage dynamic`.
Политика данных и узкие тесты: [UNICODE_FIXES.md](docs/UNICODE_FIXES.md).

После клонирования выполните команды **обычным пользователем** из корня
репозитория. Порядок подготовки чистой Debian 13 и ограничения APT описаны
в [BUILD](docs/BUILD.md); точные версии — в
[toolchain lock](toolchain/debian13-amd64.lock).

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends curl ca-certificates
bash scripts/toolchain.sh install
mkdir -p "$HOME/mc-inputs"
curl --fail --location --proto '=https' --tlsv1.2 \
  https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.18.tar.gz \
  --output "$HOME/mc-inputs/libiconv-1.18.tar.gz"
bash ./build-static-mc.sh \
  --libiconv-archive "$HOME/mc-inputs/libiconv-1.18.tar.gz" \
  --work-dir "$HOME/mc-static-build" \
  --jobs 2
```

`--install-deps` разрешает установку Debian-пакетов через sudo; без него
скрипт только проверяет точные версии зависимостей. Весь скрипт через sudo не запускайте.
Рабочий каталог должен быть новым. В нём останутся source, build, install,
logs и verification. Не перемещайте install после сборки: prefix вшит в MC.

Для static требуется также GNU libiconv1.18:
`https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.18.tar.gz`, закреплённый SHA256
в checksums/libiconv.sha256. Он собирается из исходника с --disable-shared и
--enable-extra-encodings. Link-time wrappers перенаправляют iconv-вызовы MC/GLib
и locale multibyte/regex conversions в статические codecs. Динамический control
не использует этот backend. Подробности: [STATIC_CODECS](docs/STATIC_CODECS.md).

```sh
LANG=C.UTF-8 LC_ALL=C.UTF-8 "$HOME/mc-static-build/install/bin/mc" -u
```

Статический ELF не требует динамической libc для проверенных базовых сценариев,
но нуждается в данных MC/locale/терминала. NSS может искать модули; стандартные
viewer handlers и subshell запускают внешние программы.

## Документация и проверки

* [BUILD](docs/BUILD.md): зависимости, параметры, диагностика.
* [Минимальный набор сборки](docs/MINIMAL_BUILD.md): без Python и полного Perl.
* [Разбор скриптов](docs/SCRIPT_WALKTHROUGH.md): команды, причины, побочные эффекты.
* [Runtime requirements](docs/RUNTIME_REQUIREMENTS.md).
* [Происхождение и лицензии](docs/SOURCE_PROVENANCE.md).
* [Результаты VM](docs/VALIDATION.md).
* [Независимая приёмка](docs/ACCEPTANCE.md): входные hashes, fresh build, B01/B02,
  узкие регрессии и границы доказательств.
* [Публикация владельцем](docs/PUBLISH.md): авторизация и push, не часть сборки.

```sh
./verify-static-mc.sh "$HOME/mc-static-build/install/bin/mc" ./artifacts/verify
bash tests/test_build_helpers.sh
# Необязательные расширенные тесты; Python не нужен для сборки:
sudo apt-get install --no-install-recommends python3 python3-pyte bubblewrap
python3 -m unittest discover -s tests -v
python3 tests/smoke_utf8.py \
  --binary "$HOME/mc-static-build/install/bin/mc" \
  --output ./artifacts/smoke --isolated
```

Каталоги результатов проверок должны быть новыми. Smoke использует PTY,
отдельный HOME и встроенный viewer без внешних handlers, проверяет кириллицу,
ввод и точные байты сохранения. `--isolated` требует разрешённых user namespaces.
Тестовые зависимости не являются runtime-зависимостями MC.

## Лицензирование

Существующая [Apache-2.0](LICENSE) относится к новым инструментам и документации
этого репозитория. Она **не перелицензирует MC**: предоставленный исходник
содержит собственный COPYING и указание GPL v2-or-later в README; компоненты
зависимостей имеют свои лицензии. Исправленные исходники MC распространяются
в `vendor/mc` со своими лицензиями; готовые бинарники в Git не включены.
