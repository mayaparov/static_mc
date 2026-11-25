# Проверка Unicode и редактора MC

Набор проверяет обычное чтение и запись файлов редактором, просмотр, поиск и поведение кодировок. Запускайте интерактивные тесты на отдельной установленной копии MC; используются временные файлы. Набор не проверяет все функции программы.

Нужны Linux, Python 3, компилятор C и для PTY-тестов `pyte` (`python3 -m pip install pyte`). Отдельные сценарии требуют локалей и дополнительных программ; подробности и параметры — в `--help` каждого сценария.

## Самостоятельные C-адаптеры

`editor-io.c`, `editor-utf16.c` и `codec.c` содержат извлечённые функции MC с тестовыми адаптерами, а не полный редактор. Из корня этого checkout:

```sh
python3 tests/ordinary_unicode/run_editor_io.py
python3 -m unittest discover -s tests/ordinary_unicode -p 'test_*.py' -v
python3 tests/ordinary_unicode/check_mc_unicode.py /путь/к/install/bin/mc
cc -std=c11 -Wall -Wextra -O2 tests/ordinary_unicode/codec.c -o /tmp/mc-codec-test
LC_ALL=C.UTF-8 /tmp/mc-codec-test
```

## Полный набор сценариев

```sh
python3 tests/ordinary_unicode/full_suite/check_mc_unicode.py --list
python3 -m unittest discover -s tests/ordinary_unicode/full_suite -p 'test_*.py' -v
# Все 252 сценария, по умолчанию каждый повторяется дважды:
python3 tests/ordinary_unicode/full_suite/check_mc_unicode.py /путь/к/install/bin/mc
# Выбранные сценарии:
python3 tests/ordinary_unicode/full_suite/check_mc_unicode.py /путь/к/install/bin/mc --only E,C,A- --repeat 1
```

Некоторые сценарии требуют отдельно настроенных SSH, терминальных средств или локалей. Наличие в списке не означает успешное выполнение в любой среде. `--evidence` позволяет сохранить результаты в новом каталоге.

## Дополнительные regression drivers

В `tests/` находятся отдельные проверки ввода, редактора, отображения, поиска, UTF-16, изменения размера терминала и прерывания. Для каждого файла доступны точные аргументы через `--help`. Например:

```sh
python3 tests/regression_input.py --binary /путь/к/install/bin/mc --output /tmp/mc-input-results
python3 tests/regression_eof.py --source /путь/к/main --output /tmp/mc-eof-results
python3 tests/regression_utf16.py --source /путь/к/main --output /tmp/mc-utf16-results
python3 tests/regression_utf8_codec.py --source /путь/к/main --output /tmp/mc-codec-results
```

Три последних driver генерируют C-адаптеры из заданного дерева `main`, где `edit/` и `src/` расположены в корне. Каталоги результатов должны быть новыми.

Лицензия извлечённых функций MC: [MC-COPYING](../../licenses/MC-COPYING). Условия других компонентов — в их заголовках и [LICENSE](../../LICENSE).
