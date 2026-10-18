# static_mc

Автоматизированная полностью статическая сборка **предоставленной модификации
Midnight Commander `mc-4.6.4-utf16-2` на glibc**, проверенная в Debian 13 amd64.
Это не заявление о существовании официального upstream-релиза 4.6.4,
мировом приоритете или отсутствии любых runtime-зависимостей.

## Быстрый старт

По умолчанию включены патчи сохранности UTF-16/неполного UTF-8.
Defaults: `--patch-mode patched --linkage static`. Основной продукт — static
glibc MC; dynamic служит только вспомогательным контролем/диагностикой.
Baseline: `--patch-mode unpatched`; dynamic-контроль: `--linkage dynamic`.
Политика данных и узкие тесты: [UNICODE_FIXES.md](docs/UNICODE_FIXES.md).

Получите исходный архив у его поставщика (см. [происхождение](docs/SOURCE_PROVENANCE.md)).
Архив не включён в Git и автоматически не скачивается: доверенный публичный
URL пока не установлен. После клонирования запустите **обычным пользователем**:

```sh
./build-static-mc.sh \
  --source-archive "$HOME/Downloads/mc-4.6.4-utf16-2.tar.gz" \
  --work-dir "$HOME/mc-static-build" \
  --install-deps
```

`--install-deps` разрешает установку Debian-пакетов через sudo; без него
скрипт только проверяет зависимости. Весь скрипт через sudo не запускайте.
Рабочий каталог должен быть новым. В нём останутся source, build, install,
logs и verification. Не перемещайте install после сборки: prefix вшит в MC.

```sh
LANG=C.UTF-8 LC_ALL=C.UTF-8 "$HOME/mc-static-build/install/bin/mc" -u
```

Статический ELF не требует динамической libc для проверенных базовых сценариев,
но нуждается в данных MC/locale/терминала. NSS может искать модули; стандартные
viewer handlers и subshell запускают внешние программы.

## Документация и проверки

* [BUILD](docs/BUILD.md): зависимости, параметры, диагностика.
* [Разбор скриптов](docs/SCRIPT_WALKTHROUGH.md): команды, причины, побочные эффекты.
* [Runtime requirements](docs/RUNTIME_REQUIREMENTS.md).
* [Происхождение и лицензии](docs/SOURCE_PROVENANCE.md).
* [Результаты VM](docs/VALIDATION.md).
* [Независимая приёмка](docs/ACCEPTANCE.md): входные hashes, fresh build, B01/B02,
  узкие регрессии и границы доказательств.
* [Публикация владельцем](docs/PUBLISH.md): авторизация и push, не часть сборки.

```sh
./verify-static-mc.sh "$HOME/mc-static-build/install/bin/mc" ./artifacts/verify
python3 -m unittest discover -s tests -v
sudo apt-get install --no-install-recommends python3-pyte bubblewrap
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
зависимостей имеют свои лицензии. Исходники MC и бинарники здесь не распространяются.