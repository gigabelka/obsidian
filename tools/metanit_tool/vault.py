"""Build the Obsidian vault from the cached HTML."""

from __future__ import annotations

import json
import re
import shutil
import time
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from markdownify import markdownify as generic_markdownify

from .config import (
    BUILD_REPORT_PATH,
    HTML_CACHE_DIR,
    MAX_STEM_LENGTH,
    MAX_TITLE_LENGTH,
    RESERVED_WINDOWS_NAMES,
    SECTIONS_BY_SLUG,
    VAULTS,
    SectionConfig,
    VaultConfig,
    sections_for_vault,
)
from .converter import ConvertedArticle, cleanup_markdown, convert_article, normalize_url, sanitize_alias
from .models import ArticleRef, Chapter, Manifest, Section
from .scraper import (
    cache_name_for_file,
    find_cached_image,
    image_key,
    load_manifest,
    normalize_text,
    read_cached_html,
)


@dataclass
class Record:
    cfg: SectionConfig
    section: Section
    chapter: Chapter
    article: ArticleRef
    chapter_position: int
    article_position: int
    note_rel: str
    link_target: str
    guide_moc_rel: str


def yaml_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def escape_heading(value: str) -> str:
    return value.replace("<", "&lt;")


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def truncate_words(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    if space >= limit // 2:
        cut = cut[:space]
    return cut.rstrip(" .")


def sanitize_filename(
    name: str,
    max_length: int = MAX_TITLE_LENGTH,
    fallback: str = "Без названия",
) -> str:
    text = unicodedata.normalize("NFC", name or "")
    text = text.replace("C#", "CSharp").replace("c#", "CSharp").replace("С#", "CSharp")
    text = text.replace("<", "(").replace(">", ")")
    text = text.replace("?", "？")
    text = text.replace(":", " -")
    text = text.replace("#", "№")
    text = text.replace("/", "-").replace("\\", "-").replace("|", "-")
    text = re.sub(r'[*"\[\]^]', "", text)
    text = re.sub(r"[\x00-\x1f\x7f]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.rstrip(" .")
    text = truncate_words(text, max_length).rstrip(" .")
    if not text:
        text = fallback
    if text.split(".")[0].upper() in RESERVED_WINDOWS_NAMES:
        text = "_" + text
    return text


def strip_chapter_prefix(title: str) -> str:
    cleaned = re.sub(r"^Глава\s*\d+\s*[.:]?\s*", "", title, flags=re.IGNORECASE).strip()
    return cleaned or title


def chapter_folder_name(chapter: Chapter, position: int) -> str:
    number = chapter.number if chapter.number > 0 else position
    name = sanitize_filename(strip_chapter_prefix(chapter.title), max_length=60, fallback=f"Глава {number}")
    return f"{number:02d} - {name}"


def note_file_name(chapter: Chapter, position: int, article: ArticleRef, article_position: int) -> str:
    number = chapter.number if chapter.number > 0 else position
    title = sanitize_filename(article.title, max_length=MAX_TITLE_LENGTH)
    return f"{number:02d}.{article_position:02d} - {title}.md"


def order_string(chapter: Chapter, position: int, article_position: int) -> str:
    number = chapter.number if chapter.number > 0 else position
    return f"{number:02d}.{article_position:02d}"


def guide_prefix(cfg: SectionConfig) -> str:
    """Префикс путей гайда в vault'е; пустой, если гайд лежит прямо в корне vault'а."""
    return f"{cfg.folder}/" if cfg.folder else ""


def guide_moc_path(cfg: SectionConfig) -> str:
    return f"{guide_prefix(cfg)}00 - Содержание.md"


def link_target(path: str) -> str:
    return path[:-3] if path.lower().endswith(".md") else path


def build_records(manifest: Manifest, selected_slugs: list[str] | None = None) -> dict[str, list[Record]]:
    selected = set(selected_slugs) if selected_slugs else None
    result: dict[str, list[Record]] = {}
    used_by_folder: dict[tuple[str, str], set[str]] = {}

    for section in manifest.sections:
        cfg = SECTIONS_BY_SLUG.get(section.slug)
        if cfg is None or (selected is not None and section.slug not in selected):
            continue
        records: list[Record] = []
        moc = guide_moc_path(cfg)
        for chapter_position, chapter in enumerate(section.chapters, start=1):
            if not chapter.articles:
                continue
            folder_rel = f"{guide_prefix(cfg)}{chapter_folder_name(chapter, chapter_position)}"
            folder_key = (cfg.vault.folder, folder_rel.lower())
            used = used_by_folder.setdefault(folder_key, set())
            for article_position, article in enumerate(chapter.articles, start=1):
                file_name = note_file_name(chapter, chapter_position, article, article_position)
                candidate = file_name
                suffix = 2
                while candidate.lower() in used:
                    candidate = file_name[:-3] + f" ({suffix}).md"
                    suffix += 1
                used.add(candidate.lower())
                note_rel = f"{folder_rel}/{candidate}"
                records.append(
                    Record(
                        cfg=cfg,
                        section=section,
                        chapter=chapter,
                        article=article,
                        chapter_position=chapter_position,
                        article_position=article_position,
                        note_rel=note_rel,
                        link_target=link_target(note_rel),
                        guide_moc_rel=link_target(moc),
                    )
                )
        result[section.slug] = records
    return result


def group_records_by_vault(
    records_by_slug: dict[str, list[Record]],
) -> dict[str, dict[str, list[Record]]]:
    grouped: dict[str, dict[str, list[Record]]] = {}
    for slug, records in records_by_slug.items():
        cfg = SECTIONS_BY_SLUG[slug]
        grouped.setdefault(cfg.vault.folder, {})[slug] = records
    return grouped


def build_image_map(records_by_slug: dict[str, list[Record]]) -> tuple[dict[str, str], list[tuple[Path, Path]]]:
    image_map: dict[str, str] = {}
    copies: list[tuple[Path, Path]] = []
    for records in records_by_slug.values():
        for record in records:
            cfg = record.cfg
            for url in record.article.images:
                if url in image_map:
                    continue
                cached = find_cached_image(url)
                if cached is None:
                    continue
                extension = cached.suffix.lower()
                stem = sanitize_filename(
                    Path(urlparse(url).path).stem or "image",
                    max_length=MAX_STEM_LENGTH,
                    fallback="image",
                )
                destination = f"_attachments/{cfg.guide_slug}/{image_key(url)[:10]}-{stem}{extension}"
                image_map[url] = destination
                copies.append((cached, cfg.vault.path / destination))
    return image_map, copies


def section_tags(cfg: SectionConfig) -> list[str]:
    """Корневой тег vault'а и вложенный тег раздела (без дубля ``telegram/telegram``)."""
    root_tag = cfg.vault.tag
    if cfg.slug == root_tag:
        return [root_tag]
    return [root_tag, f"{root_tag}/{cfg.slug}"]


def frontmatter(title: str, source: str, tags: list[str], extra: list[tuple[str, str]] | None = None) -> str:
    lines = ["---", f"title: {yaml_quote(title)}", f"source: {yaml_quote(source)}"]
    if extra:
        for key, value in extra:
            if key == "updated" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                lines.append(f"{key}: {value}")
            else:
                lines.append(f"{key}: {yaml_quote(value)}")
    lines.append("tags:")
    for tag in tags:
        lines.append(f"  - {tag}")
    lines.append("---")
    return "\n".join(lines) + "\n"


def article_note(
    record: Record,
    converted: ConvertedArticle,
    prev_record: Record | None,
    prev_title: str | None,
    next_record: Record | None,
    next_title: str | None,
) -> str:
    cfg = record.cfg
    display_title = converted.title or record.article.title
    tags = section_tags(cfg) + [cfg.tag]
    extra = []
    if converted.updated:
        extra.append(("updated", converted.updated))
    extra.append(("guide", cfg.guide_title))
    extra.append(("chapter", record.chapter.title))
    extra.append(
        (
            "order",
            order_string(record.chapter, record.chapter_position, record.article_position),
        )
    )

    head = frontmatter(display_title, record.article.url, tags, extra)
    body = f"# {escape_heading(display_title)}\n\n{converted.markdown.strip()}\n"

    navigation: list[str] = []
    if prev_record is not None and prev_title:
        navigation.append(f"[[{prev_record.link_target}|← {sanitize_alias(prev_title)}]]")
    navigation.append(f"[[{record.guide_moc_rel}|Содержание]]")
    if next_record is not None and next_title:
        navigation.append(f"[[{next_record.link_target}|{sanitize_alias(next_title)} →]]")

    return head + body + "\n---\n**Навигация:** " + " · ".join(navigation) + "\n"


def guide_intro(cfg: SectionConfig) -> str:
    if cfg.vault.site != "metanit":
        # Страница оглавления Telegram — набор карточек со ссылками, вводного текста нет.
        return ""
    index_path = HTML_CACHE_DIR / cfg.slug / "index.html"
    if not index_path.exists():
        return ""
    soup = BeautifulSoup(index_path.read_bytes().decode("utf-8", "ignore"), "html.parser")
    content = soup.select_one("div.item.center")
    if content is None:
        return ""
    for selector in ("h1", "div.date", "div.socBlock", "div.nav", "ol.content", "style", "script"):
        for node in content.select(selector):
            node.decompose()
    markdown = generic_markdownify(
        str(content),
        heading_style="ATX",
        bullets="-",
        strong_em_symbol="*",
    )
    return cleanup_markdown(markdown).strip()


def guide_moc(cfg: SectionConfig, records: list[Record], titles: dict[str, str]) -> str:
    head = frontmatter(
        f"Содержание — {cfg.guide_title}",
        cfg.url,
        section_tags(cfg),
    )
    intro = guide_intro(cfg)
    lines = [f"# {escape_heading(cfg.guide_title)}", ""]
    if intro:
        lines.extend([intro, ""])
    else:
        lines.extend([f"Оригинал: {cfg.url}", ""])
    lines.append("## Содержание")
    lines.append("")

    current_chapter: tuple[int, str] | None = None
    for record in records:
        chapter_key = (record.chapter.number, record.chapter.title)
        if chapter_key != current_chapter:
            current_chapter = chapter_key
            lines.append(f"### {escape_heading(record.chapter.title)}")
            lines.append("")
        order = order_string(record.chapter, record.chapter_position, record.article_position)
        title = titles.get(record.article.url, record.article.title)
        lines.append(f"- [[{record.link_target}|{order} — {sanitize_alias(title)}]]")
    return head + "\n" + "\n".join(lines).rstrip() + "\n"


def root_moc(vault: VaultConfig, records_by_slug: dict[str, list[Record]]) -> str:
    head = frontmatter(
        vault.title,
        vault.source_url,
        [vault.tag],
    )
    lines = [
        f"# {vault.title}",
        "",
        f"Офлайн-база руководств с {vault.source_label}. Собрана {date.today().isoformat()}.",
        "",
        "## Руководства",
        "",
    ]
    total_articles = 0
    for cfg in sections_for_vault(vault):
        records = records_by_slug.get(cfg.slug)
        if not records:
            continue
        chapters = len({(record.chapter.number, record.chapter.title) for record in records})
        total_articles += len(records)
        lines.append(
            f"- [[{link_target(guide_moc_path(cfg))}|{cfg.guide_title}]] — "
            f"{chapters} гл., {len(records)} ст."
        )
    lines.extend(
        [
            "",
            "## О базе",
            "",
            f"Всего руководств: {len(records_by_slug)}; статей: {total_articles}.",
            "Заметки содержат YAML-свойства, оглавления, локальные изображения и ссылки навигации.",
            "",
            f"Источник: {vault.source_url}. {vault.rights_note}",
        ]
    )
    return head + "\n" + "\n".join(lines).rstrip() + "\n"


def obsidian_config(vault: VaultConfig) -> None:
    settings_dir = vault.path / ".obsidian"
    settings_dir.mkdir(parents=True, exist_ok=True)
    app_json = settings_dir / "app.json"
    if app_json.exists():
        return
    data = {
        "newLinkFormat": "absolute",
        "useMarkdownLinks": False,
        "alwaysUpdateLinks": True,
        "attachmentFolderPath": "_attachments",
        "showUnsupportedFiles": True,
    }
    write_text_lf(app_json, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def clean_vault(vault: VaultConfig, selected: list[SectionConfig], full_build: bool) -> None:
    for cfg in selected:
        if cfg.folder:
            shutil.rmtree(vault.path / cfg.folder, ignore_errors=True)
            continue
        # Гайд лежит в корне vault'а: удаляем только сгенерированное (папки глав
        # `NN - ...` и содержание гайда), но не `.obsidian` и не прочие файлы.
        shutil.rmtree(vault.path / "_attachments" / cfg.guide_slug, ignore_errors=True)
        if vault.path.exists():
            for child in vault.path.iterdir():
                if child.is_dir() and re.match(r"^\d{2} - ", child.name):
                    shutil.rmtree(child, ignore_errors=True)
        (vault.path / guide_moc_path(cfg)).unlink(missing_ok=True)
    if full_build:
        shutil.rmtree(vault.path / "_attachments", ignore_errors=True)
        root = vault.path / vault.root_moc_name
        if root.exists():
            root.unlink()
    else:
        for cfg in selected:
            shutil.rmtree(vault.path / "_attachments" / cfg.guide_slug, ignore_errors=True)


def build_vault(clean: bool = False, section_slugs: str | None = None) -> int:
    started = time.time()
    manifest = load_manifest()
    selected_slugs = [slug.strip() for slug in section_slugs.split(",")] if section_slugs else None
    if selected_slugs:
        unknown = [slug for slug in selected_slugs if slug not in SECTIONS_BY_SLUG]
        if unknown:
            raise SystemExit(f"Неизвестные разделы: {', '.join(unknown)}")

    records_by_slug = build_records(manifest, selected_slugs)
    if not records_by_slug:
        raise SystemExit("В манифесте нет статей для сборки. Сначала выполните scrape.")

    full_build = selected_slugs is None
    grouped = group_records_by_vault(records_by_slug)
    all_records = build_records(manifest)

    titles: dict[str, str] = {}
    warnings: list[str] = []
    conversion_warnings: list[str] = []
    written = 0
    copied = 0

    for vault in VAULTS:
        vault_records = grouped.get(vault.folder)
        if not vault_records:
            continue

        selected_cfgs = [
            cfg for cfg in sections_for_vault(vault) if cfg.slug in vault_records
        ]
        vault_complete = full_build and all(
            cfg.slug in vault_records for cfg in sections_for_vault(vault)
        )
        vault.path.mkdir(parents=True, exist_ok=True)
        if clean:
            clean_vault(vault, selected_cfgs, vault_complete)

        url_to_note = {
            normalize_url(record.article.url): record.link_target
            for records in vault_records.values()
            for record in records
        }
        image_map, image_copies = build_image_map(vault_records)

        for slug, records in vault_records.items():
            cfg = SECTIONS_BY_SLUG[slug]
            converted_records: list[tuple[Record, ConvertedArticle]] = []
            for record in records:
                cache_file = HTML_CACHE_DIR / slug / cache_name_for_file(
                    record.article.file, record.article.file or "page"
                )
                html_bytes = read_cached_html(cache_file)
                if html_bytes is None:
                    warnings.append(f"нет кэша: {record.article.url}")
                    continue
                try:
                    converted = convert_article(
                        html_bytes,
                        record.article,
                        url_to_note,
                        image_map,
                        site=vault.site,
                    )
                except Exception as exc:  # noqa: BLE001 - report and continue
                    warnings.append(f"ошибка конвертации {record.article.url}: {exc}")
                    continue
                titles[record.article.url] = converted.title or record.article.title
                for warning in converted.warnings:
                    conversion_warnings.append(f"{record.article.url}: {warning}")
                converted_records.append((record, converted))

            # Replace records with successfully converted ones so navigation stays consistent.
            vault_records[slug] = [record for record, _ in converted_records]

            for index, (record, converted) in enumerate(converted_records):
                prev_record, prev_converted = (
                    converted_records[index - 1] if index > 0 else (None, None)
                )
                next_record, next_converted = (
                    converted_records[index + 1]
                    if index + 1 < len(converted_records)
                    else (None, None)
                )
                text = article_note(
                    record,
                    converted,
                    prev_record,
                    (prev_converted.title or prev_record.article.title)
                    if prev_record and prev_converted
                    else None,
                    next_record,
                    (next_converted.title or next_record.article.title)
                    if next_record and next_converted
                    else None,
                )
                write_text_lf(vault.path / record.note_rel, text)
                written += 1

            moc = guide_moc(cfg, [record for record, _ in converted_records], titles)
            write_text_lf(vault.path / guide_moc_path(cfg), moc)

        for source, target in image_copies:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            copied += 1

        root_records = {
            slug: records
            for slug, records in all_records.items()
            if SECTIONS_BY_SLUG[slug].vault == vault
            and (vault.path / guide_moc_path(SECTIONS_BY_SLUG[slug])).exists()
        }
        if root_records:
            write_text_lf(
                vault.path / vault.root_moc_name,
                root_moc(vault, root_records),
            )
            obsidian_config(vault)

    report = {
        "finished_at": date.today().isoformat(),
        "duration_seconds": round(time.time() - started, 1),
        "articles_written": written,
        "images_copied": copied,
        "vaults": sorted(grouped),
        "sections": list(records_by_slug),
        "warnings": warnings,
        "conversion_warnings": conversion_warnings,
    }
    write_text_lf(
        BUILD_REPORT_PATH,
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
    )

    print(
        f"Собрано заметок: {written}, изображений: {copied}, "
        f"предупреждений: {len(warnings) + len(conversion_warnings)}.",
        flush=True,
    )
    for warning in (warnings + conversion_warnings)[:20]:
        print(f"  ! {warning}", flush=True)
    if len(warnings) + len(conversion_warnings) > 20:
        print(f"  ... ещё {len(warnings) + len(conversion_warnings) - 20}", flush=True)
    return 0 if not warnings else 1
