# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository. All answers must be in Russian.

## What this repository is

An offline mirror of metanit.com guides and the Telegram API documentation, published as three Obsidian vaults:

- `obsidian/CSharp and .NET/` — [C# и .NET](https://metanit.com/sharp/), 540 articles, 11 guides, 86 chapters.
- `obsidian/Web Development/` — [Web](https://metanit.com/web/), 267 articles, 3 guides (JavaScript, TypeScript, React), 43 chapters.
- `obsidian/Telegram API/` — [Telegram API](https://core.telegram.org/api), one guide, 124 articles in 14 chapters: the 115 `/api/*` articles from the index plus 9 more `/api/*` pages that are linked from articles but missing from the index (last chapter "Other articles not listed in the index", list in `TELEGRAM_EXTRA_ARTICLES`). The notes are in the original English; `/method/*`, `/constructor/*` and `/type/*` pages are **not** mirrored, so links to them stay external `https://core.telegram.org/...` links.

Each vault is **generated output**. Never edit notes, MOCs, `_attachments/`, or `.obsidian/app.json` by hand — change the generator under `tools/metanit_tool/` and rebuild. The only hand-maintained code is in `tools/`; documentation, CLI output, and service text in generated notes (MOCs, navigation) are in Russian, so keep new user-facing strings Russian. The package and CLI keep their historical names (`metanit_tool`, `mirror_metanit.py`) although they now handle two sites.

`README.md` is outdated: it still describes only the two metanit vaults ("14 руководств") and omits the Telegram vault from its counts and slug list. Trust `config.py` and `test_config.py` for the real totals, not the README.

The enclosing `obsidian/` folder is also a separate, hand-maintained Obsidian library: `AscLocal.Core/`, `docs-ru/`, `Обучение .NET/`, `Содержание.base`, and the root `.obsidian/` belong to the user's notes, not to the mirror. Never delete, "clean", or regenerate anything there except the three vault folders listed above.

## Commands

A Python 3.13 virtualenv lives at `tools/.venv` (gitignored, dependencies already installed).

```powershell
# Full pipeline: download + build (5-10 min on first run, needs network)
tools\.venv\Scripts\python.exe tools\mirror_metanit.py all --clean

# Build the vaults from cached HTML only (no network)
tools\.venv\Scripts\python.exe tools\mirror_metanit.py build --clean

# Integrity check of the generated vaults
tools\.venv\Scripts\python.exe tools\mirror_metanit.py verify

# Recreate the environment if needed
python -m venv tools\.venv
tools\.venv\Scripts\python.exe -m pip install -r tools\requirements.txt
tools\.venv\Scripts\playwright.exe install chromium
```

`scrape` flags: `--sections tutorial,efcore`, `--limit 2`, `--force`, `--no-images`, `--allow-failures`. Valid section slugs are defined in [config.py](tools/metanit_tool/config.py): `tutorial`, `dotnet`, `patterns`, `net`, `algoritm`, `interview`, `aspnet6`, `aspnetmvc`, `signalr`, `grpc`, `efcore`, `javascript`, `typescript`, `react`, `telegram`.

Telegram only: `tools\.venv\Scripts\python.exe tools\mirror_metanit.py all --sections telegram --clean`.

- `scrape` exits 1 if any article/image failed and `--allow-failures` was not passed; `all` propagates that code instead of building unless `--allow-failures` is set.
- `--limit N` caps articles **per section** and spreads them across chapters, so it makes the run partial. Partial runs (`--sections` and/or `--limit`) merge their results into the existing `tools/cache/manifest.json`; a later `build` with no `--sections` rebuilds every section present in the manifest. A full scrape (no `--sections`/`--limit`) replaces the manifest and enforces expected counts.
- `build --clean` deletes selected guide folders in their vault; a full clean also removes that vault's `_attachments/` and root MOC. `build` returns 1 only when cache/conversion-exception warnings occur (missing HTML or a failed `convert_article`); unknown tags/brushes recorded as `conversion_warnings` do not change the exit code.
- `verify` returns 1 on any error.

### Vault root

`REPO_ROOT` in [config.py](tools/metanit_tool/config.py) is `tools/..` and is used for `tools/` and the cache. The generated vaults are written under `VAULT_ROOT = REPO_ROOT / "obsidian"` — the Obsidian library folder — and `VaultConfig.path` is `VAULT_ROOT / folder`. So `build` and `verify` act on `obsidian/CSharp and .NET/`, `obsidian/Web Development/` and `obsidian/Telegram API/`, never at the repo root.

If the vaults move, change `VAULT_ROOT`, not `REPO_ROOT`: changing `REPO_ROOT` would also relocate `tools/cache/` and the venv lookup. The two metanit vaults passed verify with 823 notes / 983 attachments and zero errors before the Telegram vault was added. The Telegram vault passes verify on its own: 126 notes / 24 attachments, zero errors (the metanit vaults were not rebuilt then, since their HTML cache was empty).

### Tests

Tests import `metanit_tool.*`, which resolves from the `tools` directory, so `cd tools` first:

```powershell
cd tools
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Single test
.\.venv\Scripts\python.exe -m unittest -v tests.test_converter.ConverterTests.test_metadata
```

There is no lint/type-check configuration. Tests cover the converter, filename sanitizer, and static vault/section config; the scraper, vault builder, and verifier have no unit tests — `verify` is the integration check. [test_config.py](tools/tests/test_config.py) pins the totals (11 + 3 metanit guides + 1 Telegram guide; 807 + 124 articles, 129 + 14 chapters), so adding a guide means updating those assertions too. [test_telegram.py](tools/tests/test_telegram.py) covers the Telegram index parser, URL helpers and article conversion with inline HTML fixtures.

## Architecture

Three-stage pipeline, all driven by [mirror_metanit.py](tools/mirror_metanit.py):

1. **scrape** ([scraper.py](tools/metanit_tool/scraper.py)) — Playwright-driven downloader. Parses each section index (`ol.content` → chapters → articles) and writes `tools/cache/manifest.json`; caches article HTML under `tools/cache/html/<slug>/` and images under `tools/cache/images/`. Chapter numbers come from `Глава N` in the chapter title; article titles come from the TOC link. Images are deduplicated by SHA-1 of their URL, validated by magic bytes, and fetched via `context.request` with a `urllib` fallback.
2. **build** ([vault.py](tools/metanit_tool/vault.py) + [converter.py](tools/metanit_tool/converter.py)) — converts cached HTML to Markdown and writes each vault selected by its sections. No network access. It builds a per-vault URL→note map, so links only resolve inside the same vault, and copies cached images into `_attachments/<guide_slug>/`.
3. **verify** ([verify.py](tools/metanit_tool/verify.py)) — recomputes expected note paths from the manifest and checks every vault that has sections in it against those paths.

Reports are written under `tools/cache/`: `manifest.json`, `report.json` (scrape), `build_report.json`, `verify_report.json`. The cache directory is gitignored.

`manifest.json` is the contract between stages: [models.py](tools/metanit_tool/models.py) defines `Manifest`/`Section`/`Chapter`/`ArticleRef` with `to_dict`/`from_dict`. If you change a model field, update both directions and the verify checks.

### Config is the source of truth

[config.py](tools/metanit_tool/config.py) holds every fixed decision: paths, vault list (`VaultConfig` with output folder, root MOC title/source), section list (`SectionConfig` with URL, folder name, tag, guide slug, **expected chapter/article counts**, and its `vault`), `BRUSH_LANGUAGES` (SyntaxHighlighter brush → fence language), console classes, Windows reserved names, delay/retry settings, and path/title length limits.

- `VaultConfig.site` (`"metanit"` or `"telegram"`) selects the source-specific code paths: index parser, content container, response validation, `Accept-Language`, code-block handling in the converter and the intro text of the guide MOC. `VaultConfig.tag` is the root tag of the vault's notes, `rights_note` is the copyright text in its root MOC. Code branches on `cfg.vault.site`; do not add `if slug == ...` checks.
- `SectionConfig.vault` points at one of `VAULTS`; `sections_for_vault(vault)` is the per-vault section list used by build and verify.
- A full scrape fails if a section's chapter/article count differs from `expected_chapters`/`expected_articles`. `expected_chapters == expected_articles == 0` means "not pinned yet": the check is skipped in `scrape` and `verify`; use it for a new guide until its first full scrape, then pin the real numbers in `config.py` and `test_config.py`. The `telegram` section is pinned at 14 chapters / 124 articles.
- `verify` checks each vault's manifest total only when the manifest contains exactly that vault's configured sections; otherwise the count check is skipped.
- Adding a guide means adding a `SectionConfig` with its vault, updating those expected counts (and the test totals), and rerunning the full scrape. Adding a whole new vault also means adding a `VaultConfig` to `VAULTS`.

### Conversion details worth knowing

- [converter.py](tools/metanit_tool/converter.py) extracts `<pre>` blocks from the **raw HTML string** before BeautifulSoup parses it (`_extract_code_blocks`), because unescaped generics like `Dictionary<string, string>` would otherwise be treated as tags and corrupted. Code is re-inserted via `data-code-id`.
- The raw-HTML pass also repairs site HTML that would break the parse tree: `<class="...">` → `<span class="...">`, `<h2Работа ...` → `<h2>Работа ...`, and `<spn` → `<span`. Keep those repairs before soup parsing.
- `ObsidianConverter` subclasses markdownify and overrides `convert_pre`, `convert_div` (question callouts), `img` → `![[...]]`, `a` → `[[...]]`, `span.b`/`span.bb` → bold, `span.ii` → italic, and `sup`/`sub` passthrough. It carries per-conversion code blocks on a class attribute — remember to assign `converter.code_blocks` before `convert()`.
- `_prepare` handles the rest of the metanit markup: `pre.brush:<lang>`, console output inside `div.console`, `div.question` → `[!question]` callout, first table row `td` → `th`, image URLs made absolute and mapped to `_attachments`, internal links mapped to vault paths, and `div.dop` links collected into a `## Дополнительные материалы` section.
- `cleanup_markdown` collapses blank lines and NBSP but must never rewrite fenced code; `escape_literal_html` escapes literal tags in prose while preserving code, inline code, `<sup>`/`<sub>`, and autolinks. Tests in [test_converter.py](tools/tests/test_converter.py) pin these behaviors.
- Article titles come from the TOC entry, not the page heading. `h1` is treated as chapter chrome and removed; `h2` is removed unless the `h1` matches the TOC title (then `h2` is a real section heading). Page chrome (`div.date`, `div.socBlock`, `div.nav`, scripts/styles, Yandex blocks) is removed.

### Telegram specifics

- The source is the index page `https://core.telegram.org/api` ([scraper.py](tools/metanit_tool/scraper.py) `parse_telegram_index`). Chapters are the `h3` headings after `h3#telegram-api` (the Bot API / TDLib / Gateway API blocks before it are skipped); articles are `/api/...` links in `h4`. An `h3` that is itself a link to an article (for example "Managed bots") is a chapter whose first article is that link. Links outside `/api/` (`/methods`, `/schema`, `/mtproto/...`) are not articles. Chapters without articles are dropped and chapter numbers are sequential.
- Cache file names are the path after `/api/` with `/` replaced by `__` (`bots/ai` → `bots__ai.html`), so `ai` and `bots/ai` do not collide.
- After a scrape, `find_telegram_orphans` lists `/api/...` links found in article bodies that are missing from the index. They are only reported in `report.json` (`orphans`) and on the console (`.json`/`.md` URLs are ignored); the real articles among them were added by hand to `TELEGRAM_EXTRA_ARTICLES` in `config.py` (titles from the pages' `h1`). If a rescrape reports new orphans, review them and extend that list, then update the pinned counts.
- Articles live in `div#dev_page_content`. The article title comes from the index, there is no update date. The converter (`_convert_telegram_article`) removes HTML comments and `a.anchor`, shifts heading levels so the smallest one becomes `##`, strips `<a>` tags inside `<pre>` (TL schemas link every type; fence language `tl`, or `language-*` if present), turns `#anchor` links into `[[#Heading|text]]` (or plain text when the heading is unknown or contains `# | ^ [ ] :`) and keeps links to `/method/`, `/constructor/`, `/type/` as absolute external links. None of the metanit-specific repairs (`<class=`, `<spn`, `div.question`, `div.dop`) apply.
- The site answers plain HTTP with a Chrome UA; Playwright is still used for uniformity, with the plain `urllib` fallback. Every page also has a `/<path>.md` alternate (`<link rel="alternate" type="text/markdown">`), which is not used by the current pipeline.

### Vault layout invariants

- Each vault has its own root MOC `00 - <vault folder>.md` (`obsidian/CSharp and .NET/00 - CSharp and .NET.md`, `obsidian/Web Development/00 - Web Development.md`, `obsidian/Telegram API/00 - Telegram API.md`); each guide has `<guide folder>/00 - Содержание.md`; notes live in numbered chapter folders as `NN.MM - Title.md`. The Telegram guide has `SectionConfig.folder == ""`: it sits directly in the vault root (`obsidian/Telegram API/00 - Содержание.md` and chapter folders `01 - Getting started/` … next to the root MOC). Use `guide_prefix`/`guide_moc_path` from [vault.py](tools/metanit_tool/vault.py) for guide paths, never `cfg.folder` directly. For such a guide `clean_vault` removes only the root-level `NN - ...` folders, its guide MOC and its `_attachments/<guide_slug>/`, so `.obsidian/` and foreign files survive.
- Every vault has its own `_attachments/<guide_slug>/` and `.obsidian/app.json`; wikilinks and image embeds are vault-relative and never cross vaults. `obsidian_config` only writes `app.json` when it is absent, so user settings survive a rebuild.
- Filenames are sanitized by `sanitize_filename`: `C#`/`c#`/`С#` → `CSharp`, `<`/`>` → parentheses, `?` → fullwidth `？`, `:` → ` -`, `#` → `№`, `/`/`\`/`|` → `-`, `*"[]^` and control chars removed, reserved names prefixed with `_`. Titles are truncated to 80 chars, image stems to 40, chapter folders to 60; paths must stay under 240. Duplicate note names in a chapter folder get ` (2)`, ` (3)`, … suffixes (case-insensitive).
- All files are UTF-8 with LF and no BOM. `verify` rejects BOM, CRLF, non-UTF-8, missing frontmatter keys (`title`, `source`, `guide`, `chapter`, `order`), a `source` that doesn't match the manifest, bodies under 100 chars, NBSP in prose, raw `brush:`/`class="brush` markers or `&nbsp;`, unbalanced code fences, wikilinks/embeds pointing at nonexistent notes or attachments (in prose, not inside code), forbidden filename characters, trailing spaces/dots in path segments, invalid images, and paths over `MAX_PATH_LENGTH`. It also requires every article link in its guide MOC and every guide link in the root MOC, and the note count to equal articles + guide MOCs + root MOC.
- Wikilinks use absolute vault paths without `.md` (`newLinkFormat: absolute`), with `|alias`. Navigation (`← prev · Содержание · next →`) is appended to every note by `vault.article_note`.

### Site access notes

metanit blocks Playwright's default `HeadlessChrome` UA with 403 — requests use a real Chrome UA and `ru-RU` headers. The scraper launches browsers in order: Edge (`channel="msedge"`), Chrome, bundled Chromium; falls back to plain `urllib` if all fail. JavaScript is disabled and non-document resources (images, CSS, XHR, fetch) are aborted during page navigation; images are downloaded separately. Scraping is sequential with a small random delay (0.15–0.25 s); keep it that way to avoid blocks. Each site gets its own browser context (the Telegram one uses `en-US` headers).
