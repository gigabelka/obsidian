# Metanit → Obsidian

Офлайн-база из 14 руководств сайта metanit.com — разделы [C# и .NET](https://metanit.com/sharp/) и [Web](https://metanit.com/web/), собранная в два независимых Obsidian-vault'а.

## Что получилось

- [`obsidian/CSharp and .NET/`](obsidian/CSharp%20and%20.NET/) — 540 статей, 11 руководств, 86 глав.
- [`obsidian/Web Development/`](obsidian/Web%20Development/) — 267 статей, 3 руководства, 43 главы: JavaScript, TypeScript, React.

Каждую папку открывайте в Obsidian отдельно: **Open folder as vault**. У каждого vault'а свой `.obsidian/` и свой `_attachments/`.

- Одна заметка на статью, главы — папки, внутри — нумерованные заметки.
- YAML-свойства (`title`, `source`, `guide`, `chapter`, `order`, `updated`, `tags`).
- Локальные изображения в `_attachments/`.
- Wikilinks, оглавление каждого руководства и корневой MOC.
- Навигация «предыдущая / содержание / следующая» в каждой заметке.

Структура (оба vault'а лежат в папке-библиотеке `obsidian/`):

```
obsidian/CSharp and .NET/
  00 - CSharp and .NET.md
  _attachments/<guide>/<hash>-<name>.<ext>
  01 - Полное руководство по CSharp 14 и .NET 10/
    00 - Содержание.md
    01 - Введение в CSharp/
      01.01 - Язык CSharp и платформа .NET.md
      ...
  02 - Дополнительное руководство по платформе .NET/
  ...

obsidian/Web Development/
  00 - Web Development.md
  _attachments/<guide>/<hash>-<name>.<ext>
  01 - Руководство по JavaScript/
    00 - Содержание.md
    01 - Введение в JavaScript/
      01.01 - <название статьи>.md
      ...
  02 - Руководство по TypeScript/
  03 - Руководство по React/
```

В путях `C#` заменён на `CSharp`, а символы, недопустимые в Windows или ломающие wikilinks (`#`, `?`, `:`, `<`, `>`, `/`, `|`), санитизированы. В самих заметках заголовки остаются оригинальными.

## Быстрый старт

Зависимости уже стоят в `tools/.venv`. Если нужно пересоздать окружение:

```powershell
python -m venv tools\.venv
tools\.venv\Scripts\python.exe -m pip install -r tools\requirements.txt
tools\.venv\Scripts\playwright.exe install chromium   # если нет Edge/Chrome
```

Полная сборка:

```powershell
cd c:\MyProj\obsidian
tools\.venv\Scripts\python.exe tools\mirror_metanit.py all --clean
tools\.venv\Scripts\python.exe tools\mirror_metanit.py verify
```

`all` скачивает страницы и собирает vault. Полный первый прогон занимает около 5–10 минут (зависит от сети).

## Команды

| Команда | Назначение |
|---|---|
| `mirror_metanit.py scrape` | скачать индексы, статьи и изображения в `tools/cache/` |
| `mirror_metanit.py build --clean` | собрать vault из кэша, без сети |
| `mirror_metanit.py all --clean` | `scrape` + `build` |
| `mirror_metanit.py verify` | проверить количество заметок, ссылки, изображения, fences |

Полезные флаги:

- `--sections tutorial,efcore` — только выбранные разделы.
- `--limit 2` — по 2 статьи на раздел для быстрой проверки.
- `--force` — игнорировать кэш HTML.
- `--no-images` — не скачивать изображения (в заметках останутся URL).
- `--allow-failures` — не завершаться с ошибкой при сбоях.

Список slug'ов: `tutorial`, `dotnet`, `patterns`, `net`, `algoritm`, `interview`, `aspnet6`, `aspnetmvc`, `signalr`, `grpc`, `efcore`, `javascript`, `typescript`, `react`.

Полный `scrape` без `--sections` скачивает все 14 руководств и сверяет количество глав и статей с ожидаемым в конфигурации.

## Как это работает

1. `scrape` загружает `ol.content` со страниц разделов и строит `tools/cache/manifest.json` с главами и порядком статей. HTML статей и изображения кэшируются; повторный запуск не ходит в сеть.
2. `build` конвертирует кэш в Markdown: `pre.brush:*` → fenced-блоки с языком, `div.console`/`pre.sh` → `text`, `span.b`/`span.ii` → bold/italic, `div.question` → callout `[!question]`, картинки → `![[...]]`.
3. `verify` сверяет заметки с манифестом, проверяет wikilinks, изображения, имена файлов, frontmatter и парность code fence.

Кэш и отчёты: `tools/cache/` (`manifest.json`, `report.json`, `build_report.json`, `verify_report.json`).

## Playwright и доступ к сайту

- Используется установленный Edge/Chrome (`channel="msedge"` → `"chrome"` → bundled Chromium).
- Стандартный User-Agent Playwright (`HeadlessChrome`) metanit блокирует с 403, поэтому задаётся обычный Chrome-UA.
- Запросы идут последовательно с паузой; есть retry и HTTP-fallback.
- Если браузер не найден: `tools\.venv\Scripts\playwright.exe install chromium`.

## Тесты

```powershell
cd tools
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Права

Материалы принадлежат автору сайта [metanit.com](https://metanit.com/). Копия предназначена для личного офлайн-чтения; не публикуйте её как собственный контент.
