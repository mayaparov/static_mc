# Runtime requirements

**Актуализация 2026-10-25:** текущий recipe использует статическую GNU libiconv
1.18 и wrappers для MC/GLib и locale/regex conversions. Исторические записи
ниже про candidate07 и ранние проверки не описывают весь текущий охват.
UTF-16 и legacy-кодировки проверялись позднее; преобразования в заявленном
контракте не требуют glibc gconv `.so`. См. [STATIC_CODECS.md](STATIC_CODECS.md)
и контрольный протокол в [BUILD.md](BUILD.md). Это не расширяет контракт
на произвольные NSS/network backends или внешние helpers.

Статический glibc ELF — не гарантия полной независимости программы от системы.
Проверена предоставленная модификация на Linux x86-64, не все режимы MC.

## Проверенное достаточное окружение

* Полный installed prefix по пути, указанному configure, а не один файл mc.
  Программа читает mc.charsets, mc.ext, mc.lib, Syntax/extfs и другие данные.
* Терминал/PTY и доступные кириллические символы; TERM соответствует терминалу.
* `LANG=C.UTF-8 LC_ALL=C.UTF-8` **и locale data**, в тесте `/usr/lib/locale/C.utf8`.
  Эта модификация сама проверяет суффикс UTF-8 в LANG; одного LC_ALL недостаточно.
* Доступные HOME, временный каталог и права на редактируемые файлы.
* Для ограниченного NSS — локальные passwd/group с нужными UID/GID и files
  в nsswitch.conf. Не менять NSS рабочего компьютера ради теста: используйте изоляцию.

В bubblewrap editor и встроенный viewer работали без системных .so, shell/file
и gconv-модулей, но с полным prefix и данными окружения. Это не доказанный
наименьший набор файлов. Тестовый sandbox также предоставляет /proc, /dev, /tmp.

## Подтверждённые ограничения

* Без locale data или с LANG=C кириллица отображается неправильно, введённый
  текст теряется. Exit 0 и формальная валидность UTF-8 не доказывают успех.
* Для TERM=xterm без terminfo сработал fallback S-Lang. Неизвестный TERM без
  записи дал код 1. Для общего случая обеспечьте соответствующую terminfo.
* При пустых passwd/group и files systemd NSS сам MC пытался открыть
  libnss_systemd.so.2; попытки неуспешны и нефатальны для проверенных панелей.
  Нет DT_NEEDED не означает, что glibc никогда не попробует dlopen.
* Subshell запускает внешний Bash; `-u` его отключает, но не другие helpers.
* Стандартный viewer через mc.ext вызывает shell/file. Без них в отрицательном
  тесте текст не показан, несмотря на exit 0. Smoke использует отдельный HOME
  с `$HOME/.mc-4.6.4/bindings`:

```text
default/*
	View=
```

Это тестовая конфигурация встроенного viewer, не default установленных правил.
Архивы, extfs, меню и произвольные команды могут требовать дополнительные утилиты.

## Границы ранней проверки (историческая запись до static codecs)

В ранней проверке не покрывались UTF-16, другие перекодировки, перенос locale data между glibc, LDAP/DNS и
успешная загрузка NSS, все владельцы/группы, все VFS, большие файлы, все
редакторские операции, старые ядра и другие архитектуры. Другие перекодировки
в раннем glibc-backend могли потребовать gconv .so; это не требование текущего static-codecs backend.
Отображение проверялось через восстановление PTY-экрана pyte, не экспертизой шрифта.

Источники экспериментальных выводов и границы — [VALIDATION.md](VALIDATION.md).
Новые короткие smoke-тесты не заменяют полный исторический proof pack.

## Completion candidate07: актуальные дополнительные проверки

ELF SHA256 `b39738b110c09aec1a48d9db1e8ea0e0c9aa010474d7c023772f196020398e7d`,
compiled prefix `/home/builder/completion-20261022-01/review-static-07/install`.
Не переносить содержимое в другой prefix без пересборки и новой проверки.

Full-prefix restore в empty filesystem повторён для editor/input/save и builtin
viewer: exact files, expected text, exit0/no-force. Отдельная парная проверка
default mc.ext без пользовательского bindings: без helpers текст отсутствует
даже при exit0; с `/bin/sh`, `file`, `cat`, `grep`, `sed`, magic database и их
динамической library closure текст виден, bytes неизменны, exit0/no-force.
Этот достаточный helper set не заявлен минимальным. Внешние helpers могут быть
динамическими, хотя сам MC статический. Archive/VFS/open handlers не покрыты.
Первый опыт default handlers не стартовал из-за missing /etc/terminfo mountpoint;
исправленный fresh опыт07b не заменяет его историческую запись.

Installed legacy list: ASCII/ISO-8859-1/2/5, CP1250/1251/437/850/852/866,
KOI8-R/U — single-byte paths. UTF8 имеет отдельный Unicode terminal path,
UTF16BE/LE — document codecs, не terminal display protocols. Произвольные
добавленные пользователем multibyte/stateful legacy codepages не квалифицированы.

Native input CP1251/CP866/KOI8-R проверен побайтно на candidate07. UTF16 document
input/reopen имеется в regression_input, но не проверен в empty-filesystem smoke.
Locale=C/POSIX без кириллической классификации не поддерживается как режим
русской работы. Configured KOI8-R display при effective CP1251 locale проверен
для viewer; это не произвольная независимость всей отрисовки от locale.

Safe save default сохраняет original при проверенном RLIMIT_FSIZE short-write;
explicit quick-save обрезает original. Stable local symlink/hardlink требует
default-Cancel подтверждения перед заменой отдельным файлом. Это не race-free
защита: concurrent path replacement, ENOSPC/EIO/fsync/power-loss durability не
доказаны. Ввод одиночного непредставимого символа из UTF8 terminal даёт сообщение,
не вставляет символ, позволяет продолжить представимым вводом; recovery bulk
paste при таком отказе не квалифицирована. Undo через Save не отменил X в двух
GUI controls; перед Save обычные undo/delete tests проходят.

Владелец явно согласовал для candidate07 safe-save по умолчанию, включая замену
inode обычных файлов, с подтверждением замены стабильных локальных ссылок.
Это решение о policy не отменяет перечисленных ограничений и не является
полной release acceptance или обещанием сохранения всех ACL/xattrs.