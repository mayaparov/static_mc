# Сборка

## Поддерживаемая среда

Debian 13 amd64, GCC 14, glibc. Конкретная чистая проверка и версии приведены
в [VALIDATION.md](VALIDATION.md). Другие ОС/архитектуры намеренно отвергаются,
а не объявляются поддержанными без тестов. Нужны Bash, Python 3 (в том числе
tarfile data filter), dpkg, coreutils и обычные Debian base utilities.

Проверенный расширенный набор (не доказанный минимальный):

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  gcc make binutils libc6-dev libgcc-14-dev pkgconf libglib2.0-dev \
  libsysprof-capture-4-dev libpcre2-dev libgpm-dev libslang2-dev \
  gettext perl mawk file python3 patch
```

libc6-dev предоставляет glibc static archives; отдельный пакет glibc-static
не нужен. libgcc-14-dev — libatomic.a; GLib требует также PCRE2/sysprof.
S-Lang и GPM требуют .a, одних runtime .so недостаточно. В Debian 13
GLib headers/libglib-2.0.a принадлежат libgio-2.0-dev, который подтягивается
через libglib2.0-dev. Popt встроен. Autoconf/Automake не нужны: готовые
configure/Makefile.in есть в архиве. Нет необходимости в musl или ncurses-dev.

## Интерфейс

```sh
./build-static-mc.sh --source-archive /absolute/input.tar.gz \
  --work-dir "$HOME/mc-static-build" --jobs 2 --install-deps
```

Обязательные параметры — source-archive и work-dir. jobs по умолчанию 2;
без install-deps apt не запускается. Архив проверяется до установки пакетов.
Каталог должен отсутствовать; повторять после ошибки нужно с новым work-dir.
Скрипт не удаляет старые результаты. Рабочий путь ограничен ASCII буквами,
цифрами и `/._-`: старые autotools не обещают работу с пробелами/метасимволами.

Выход: `WORK/install/bin/mc` и полное дерево `WORK/install`, логи и ELF-паспорт.
Сборка не выполняется от root, не устанавливает MC в /usr и не меняет исходники
в оригинальном архиве. Default применяет патчи к свежей распаковке; baseline —
`--patch-mode unpatched`. Полные defaults: `--patch-mode patched --linkage static`.
Основной продукт — static glibc MC; `--linkage dynamic` — только вспомогательный
контроль, не замена продукта.
См. [UNICODE_FIXES.md](UNICODE_FIXES.md). apt меняет пакеты только по явному флагу.
Генерация `source/.../po/ru.gmo` штатна; `logs/source-before.json` фиксирует
распаковку, `logs/source-patched.json` — состояние после patch series,
`logs/source-after.json` — после сборки. Применённые патчи отделяются от генерации.

## Существенные параметры

* `PKG_CONFIG='pkg-config --static'`: транзитивные статические зависимости GLib.
* `--with-screen=slang`: системный S-Lang из Debian .a.
* `CPPFLAGS=-I.../src`: include path из проверенного рецепта этой модификации.
* `LDFLAGS=-static`: статическая линковка, включая libc.
* `LIBS='-lm -ldl'`: дополнительные библиотеки сохранённого успешного рецепта.
* Остальные возможности — результаты автообнаружения; config.log/config.h
  сохраняются в build. Флаги оптимизации не подменяются.

Параметры `--static` у pkg-config и `LDFLAGS=-static` выше относятся к основной
static-сборке. Dynamic-контроль использует обычный pkg-config и пустой LDFLAGS;
сохраняет file/readelf/ldd и требует INTERP, не вызывает static verifier.

Старые configure.static, SlackBuild и bootstrap не вызываются. Они имеют
другие настройки/ошибки и не соответствуют этому Debian-рецепту.

## Диагностика

Сначала смотрите logs/exit-code.txt и driver.log, затем configure.log,
build.log или install.log. Подробный configure log — build/config.log.
Предупреждения NSS при линковке ожидаемы и не удаляются из логов.
Отсутствующие .a дают ошибки линкера; не «исправляйте» их удалением -static.

verify-static-mc.sh требует доверенный не-stripped бинарник: nm-проверка
glibc — часть его контракта. Проверяются file, отсутствие INTERP/DYNAMIC/NEEDED,
glibc-маркеры, диагностическое сообщение и код 1 ldd. Одна ошибка ldd не
считается успехом. Проверка не доказывает точную версию glibc или отсутствие
условных dlopen. Не использовать ldd с недоверенными сторонними программами.

Побайтно одинаковый ELF не обещается: пути prefix, debug info и другие
параметры влияют на результат. Не переносите установленное дерево после
сборки: пути данных заданы на configure, одиночный relocatable MC не проверен.