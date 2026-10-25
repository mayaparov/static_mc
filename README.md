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

Две команды на **Debian 13 amd64** с установленными Git и sudo.
Запускайте обычным пользователем, не через `sudo`:

```sh
git clone --branch main --single-branch https://github.com/mayaparov/static_mc.git
./static_mc/build.sh
```

`build.sh` проверяет исходники, устанавливает точные версии зависимостей через
sudo/APT, получает libiconv по HTTPS с проверкой SHA256 и запускает сборку
со структурной проверкой статического ELF. Python не нужен. Для закрытого
репозитория GitHub при HTTPS-клонировании нужен токен вместо пароля аккаунта;
скрипт сборки не запрашивает и не хранит GitHub credentials.

По умолчанию результат — `$HOME/mc-static-build/install/bin/mc`, архив
кэшируется в `$HOME/mc-inputs`. Рабочий каталог должен быть новым; повторный
запуск: `./static_mc/build.sh --work-dir "$HOME/mc-static-build-02" --jobs 2`.
В нём останутся source, build, install, logs и verification. Не перемещайте
install после сборки: prefix вшит в MC.

Другие версии Debian и архитектуры не поддерживаются. Если закреплённые версии
недоступны в APT, скрипт остановится, не подменяя их. Подготовка чистой Debian,
ручной/offline-путь и диагностика: [BUILD](docs/BUILD.md); точные версии —
в [toolchain lock](toolchain/debian13-amd64.lock).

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

* [Сборка и диагностика](docs/BUILD.md).
* [Минимальные зависимости](docs/MINIMAL_BUILD.md).
* [Закреплённые версии](docs/TOOLCHAIN.md).
* [Runtime requirements](docs/RUNTIME_REQUIREMENTS.md).
* [Статические кодировки](docs/STATIC_CODECS.md).
* [Происхождение и лицензии](docs/SOURCE_PROVENANCE.md).

Структурная проверка ELF выполняется автоматически. Повторная проверка
доверенного бинарника в новый каталог:

```sh
./verify-static-mc.sh "$HOME/mc-static-build/install/bin/mc" ./artifacts/verify
```

`main` содержит исходники и средства сборки; расширенные тесты, их зависимости,
инженерные заметки и исторические протоколы сохранены отдельно в ветке `testing`.
Python/pyte/bubblewrap не нужны для сборки. Проверяйте тестовую ветку вместе
с соответствующей ей версией исходников; результаты старого ELF не являются
автоматической приёмкой новой сборки.

## Лицензирование

Существующая [Apache-2.0](LICENSE) относится к новым инструментам и документации
этого репозитория. Она **не перелицензирует MC**: предоставленный исходник
содержит собственный COPYING и указание GPL v2-or-later в README; компоненты
зависимостей имеют свои лицензии. Исправленные исходники MC распространяются
в `vendor/mc` со своими лицензиями; готовые бинарники в Git не включены.
