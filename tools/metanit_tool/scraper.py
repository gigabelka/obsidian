"""Playwright-based downloader and index parser for metanit.com."""

from __future__ import annotations

import hashlib
import json
import random
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from .config import (
    ACCEPT_LANGUAGE,
    HTML_CACHE_DIR,
    IMAGE_CACHE_DIR,
    MANIFEST_PATH,
    PAGE_DELAY_RANGE_SECONDS,
    REMOVED_METANIT_HOSTS,
    REPORT_PATH,
    REQUEST_TIMEOUT_MS,
    RETRY_ATTEMPTS,
    RETRY_BACKOFF_SECONDS,
    SECTIONS,
    SECTIONS_BY_SLUG,
    TELEGRAM_ACCEPT_LANGUAGE,
    TELEGRAM_EXTRA_ARTICLES,
    TELEGRAM_EXTRA_CHAPTER,
    USER_AGENT,
    SectionConfig,
)
from .models import ArticleRef, Chapter, Manifest, Section


class ScrapeError(RuntimeError):
    pass


def ensure_dirs() -> None:
    HTML_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def normalize_text(value: str) -> str:
    return " ".join(value.replace("\xa0", " ").replace("\r", " ").split())


def iso_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def launch_browser(playwright) -> Browser:
    errors: list[str] = []
    for kwargs in ({"channel": "msedge"}, {"channel": "chrome"}, {}):
        try:
            return playwright.chromium.launch(headless=True, **kwargs)
        except Exception as exc:  # noqa: BLE001 - report all launch failures
            errors.append(f"{kwargs or 'bundled chromium'}: {exc}")
    raise ScrapeError(
        "Не удалось запустить браузер Playwright. Установите его командой "
        "`tools\\.venv\\Scripts\\playwright.exe install chromium`.\n"
        + "\n".join(errors)
    )


def _route_handler(route) -> None:
    request = route.request
    host = (urlparse(request.url).hostname or "").lower()
    if any(blocked in host for blocked in REMOVED_METANIT_HOSTS):
        route.abort()
        return
    if request.resource_type in {"image", "media", "font", "stylesheet", "xhr", "fetch"}:
        route.abort()
        return
    route.continue_()


SITE_ACCEPT_LANGUAGE = {
    "metanit": ACCEPT_LANGUAGE,
    "telegram": TELEGRAM_ACCEPT_LANGUAGE,
}


def make_context(browser: Browser, site: str = "metanit") -> BrowserContext:
    accept_language = SITE_ACCEPT_LANGUAGE.get(site, ACCEPT_LANGUAGE)
    context = browser.new_context(
        user_agent=USER_AGENT,
        locale="en-US" if site == "telegram" else "ru-RU",
        timezone_id="Europe/Moscow",
        viewport={"width": 1366, "height": 900},
        java_script_enabled=False,
    )
    context.set_extra_http_headers({"Accept-Language": accept_language})
    context.route("**/*", _route_handler)
    return context


def http_get(url: str, site: str = "metanit") -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": SITE_ACCEPT_LANGUAGE.get(site, ACCEPT_LANGUAGE),
        },
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_MS / 1000) as response:
        return response.read()


def validate_page(body: bytes, site: str) -> None:
    """Бросает ScrapeError, если ответ не похож на страницу сайта."""
    if site == "telegram":
        if b"dev_page_content" not in body:
            raise ScrapeError("не найден div#dev_page_content")
        return
    if "Доступ запрещён" in body.decode("utf-8", "ignore"):
        raise ScrapeError("403 / доступ запрещён")
    if b"item center" not in body and b"item menC" not in body:
        soup = BeautifulSoup(body.decode("utf-8", "ignore"), "html.parser")
        if soup.select_one("div.item.center") is None:
            raise ScrapeError("не найден div.item.center")


def fetch_html(page: Page, url: str, site: str = "metanit") -> bytes:
    last_error: Exception | None = None
    for attempt in range(RETRY_ATTEMPTS):
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=REQUEST_TIMEOUT_MS)
            if response is None:
                raise ScrapeError("нет ответа")
            body = response.body()
            if response.status == 403:
                raise ScrapeError("403 / доступ запрещён")
            if response.status != 200:
                raise ScrapeError(f"HTTP {response.status}")
            validate_page(body, site)
            return body
        except Exception as exc:  # noqa: BLE001 - retry any transport error
            last_error = exc
            if attempt < RETRY_ATTEMPTS - 1:
                time.sleep(RETRY_BACKOFF_SECONDS[attempt])

    # Last resort: plain HTTP with the same browser-like headers.
    try:
        body = http_get(url, site)
        validate_page(body, site)
        return body
    except Exception as exc:  # noqa: BLE001
        raise ScrapeError(f"{url}: {last_error}; HTTP fallback: {exc}") from exc


def read_cached_html(path: Path) -> bytes | None:
    if path.exists():
        return path.read_bytes()
    return None


def write_cached_html(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def cache_name_for_file(file_name: str, fallback: str) -> str:
    stem = Path(file_name).stem if file_name else ""
    if not stem:
        stem = fallback
    stem = re.sub(r"[^0-9A-Za-z._-]+", "_", stem)
    return f"{stem}.html"


def telegram_article_url(href: str, base_url: str) -> str | None:
    """Абсолютный URL статьи ``/api/...`` без якоря или ``None`` для прочих ссылок."""
    if not href or href.startswith(("#", "javascript:", "mailto:")):
        return None
    absolute = urljoin(base_url, href).split("#", 1)[0].split("?", 1)[0].rstrip("/")
    parsed = urlparse(absolute)
    if parsed.netloc != urlparse(base_url).netloc:
        return None
    if not parsed.path.startswith("/api/") or parsed.path == "/api/":
        return None
    if parsed.path.endswith((".json", ".md")):
        # Файлы данных и markdown-версии страниц, а не статьи.
        return None
    return absolute


def telegram_article_file(url: str) -> str:
    """Имя файла кэша: путь после ``/api/`` с ``/`` → ``__`` (``bots/ai`` ≠ ``ai``)."""
    path = urlparse(url).path
    tail = path[len("/api/"):] if path.startswith("/api/") else path.strip("/")
    return tail.replace("/", "__")


def _heading_anchor(heading) -> str:
    anchor = heading.find("a", class_="anchor")
    if anchor is None:
        return ""
    return str(anchor.get("name") or anchor.get("id") or "")


def _heading_text(heading) -> str:
    clone = BeautifulSoup(str(heading), "html.parser")
    for node in clone.select("a.anchor"):
        node.decompose()
    return normalize_text(clone.get_text(" ", strip=True))


def _heading_article_link(heading, base_url: str) -> tuple[str, str] | None:
    """Первая ссылка на статью ``/api/...`` в заголовке: ``(url, текст ссылки)``."""
    for link in heading.find_all("a", href=True):
        if "anchor" in (link.get("class") or []):
            continue
        url = telegram_article_url(link["href"], base_url)
        if url:
            return url, normalize_text(link.get_text(" ", strip=True))
    return None


def parse_telegram_index(
    html_bytes: bytes,
    cfg: SectionConfig,
    extra_articles: tuple[tuple[str, str], ...] = TELEGRAM_EXTRA_ARTICLES,
) -> Section:
    """Оглавление https://core.telegram.org/api.

    Главы — ``h3`` после ``h3#telegram-api`` (блоки Bot API, TDLib и Gateway API
    пропускаются). Статьи — ссылки ``/api/...`` в ``h4``. Если сам ``h3`` — ссылка
    на статью, она становится первой статьёй главы. Ссылки вне ``/api/`` пропускаются.
    ``extra_articles`` — статьи вне оглавления, добавляются последней главой.
    """
    soup = BeautifulSoup(html_bytes.decode("utf-8", "ignore"), "html.parser")
    content = soup.select_one("div#dev_page_content")
    if content is None:
        raise ScrapeError(f"{cfg.slug}: не найден div#dev_page_content на странице раздела")

    chapters: list[Chapter] = []
    seen: set[str] = set()
    started = False
    current: Chapter | None = None

    def add_article(chapter: Chapter, url: str, title: str) -> None:
        if url in seen or not title:
            return
        seen.add(url)
        chapter.articles.append(
            ArticleRef(url=url, file=telegram_article_file(url), title=title)
        )

    for heading in content.find_all(["h2", "h3", "h4"]):
        name = heading.name
        if not started:
            if name == "h3" and _heading_anchor(heading) == "telegram-api":
                started = True
            continue
        if name == "h2":
            break
        if name == "h3":
            title = _heading_text(heading)
            current = Chapter(number=len(chapters) + 1, title=title)
            chapters.append(current)
            link = _heading_article_link(heading, cfg.url)
            if link is not None:
                add_article(current, link[0], link[1] or title)
        elif current is not None:
            link = _heading_article_link(heading, cfg.url)
            if link is not None:
                add_article(current, link[0], link[1] or _heading_text(heading))

    # Статьи, которых нет в оглавлении, но на которые ссылаются другие страницы.
    if extra_articles:
        extra = Chapter(number=len(chapters) + 1, title=TELEGRAM_EXTRA_CHAPTER)
        for path, extra_title in extra_articles:
            add_article(extra, f"{cfg.url.rstrip('/')}/{path}", extra_title)
        chapters.append(extra)

    # Нумерация глав должна быть сплошной после отбрасывания пустых.
    chapters = [chapter for chapter in chapters if chapter.articles]
    for number, chapter in enumerate(chapters, start=1):
        chapter.number = number
    if not chapters:
        raise ScrapeError(f"{cfg.slug}: не удалось разобрать оглавление")

    title = cfg.guide_title
    if soup.title and soup.title.get_text(strip=True):
        title = normalize_text(soup.title.get_text(" ", strip=True))
    return Section(slug=cfg.slug, url=cfg.url, title=title, chapters=chapters)


def find_telegram_orphans(section: Section, cfg: SectionConfig) -> list[str]:
    """``/api/...`` ссылки из скачанных статей, которых нет в оглавлении."""
    known = {article.url for chapter in section.chapters for article in chapter.articles}
    orphans: set[str] = set()
    for chapter in section.chapters:
        for article in chapter.articles:
            cache_file = HTML_CACHE_DIR / cfg.slug / cache_name_for_file(article.file, "page")
            data = read_cached_html(cache_file)
            if data is None:
                continue
            soup = BeautifulSoup(data.decode("utf-8", "ignore"), "html.parser")
            content = soup.select_one("div#dev_page_content")
            if content is None:
                continue
            for link in content.find_all("a", href=True):
                url = telegram_article_url(link["href"], article.url)
                if url and url not in known:
                    orphans.add(url)
    return sorted(orphans)


def parse_index(html_bytes: bytes, cfg: SectionConfig) -> Section:
    if cfg.vault.site == "telegram":
        return parse_telegram_index(html_bytes, cfg)
    soup = BeautifulSoup(html_bytes.decode("utf-8", "ignore"), "html.parser")
    toc = soup.find("ol", class_="content")
    if toc is None:
        raise ScrapeError(f"{cfg.slug}: не найден ol.content на странице раздела")

    chapters: list[Chapter] = []
    for li in toc.find_all("li", recursive=False):
        paragraph = li.find("p", recursive=False)
        chapter_link = paragraph.find("a", href=True) if paragraph else None
        if chapter_link is None:
            chapter_link = li.find("a", href=True)
        if chapter_link is None:
            continue
        chapter_title = normalize_text(chapter_link.get_text(" ", strip=True))
        sub = li.find("ol", class_="subsubcontent")
        if sub is None:
            continue
        match = re.search(r"Глава\s+(\d+)", chapter_title, re.IGNORECASE)
        chapter_number = int(match.group(1)) if match else len(chapters) + 1

        articles: list[ArticleRef] = []
        seen: set[str] = set()
        for sub_li in sub.find_all("li", recursive=False):
            link = sub_li.find("a", href=True)
            if link is None:
                continue
            href = link["href"]
            if href.startswith(("#", "javascript:")):
                continue
            article_url = urljoin(cfg.url, href)
            if article_url in seen:
                continue
            seen.add(article_url)
            title = normalize_text(link.get_text(" ", strip=True))
            if not title:
                continue
            file_name = Path(urlparse(article_url).path).name
            articles.append(
                ArticleRef(
                    url=article_url,
                    file=file_name or f"{chapter_number}.{len(articles) + 1}.php",
                    title=title,
                )
            )
        chapters.append(Chapter(number=chapter_number, title=chapter_title, articles=articles))

    if not chapters:
        raise ScrapeError(f"{cfg.slug}: не удалось разобрать оглавление")

    section_title = cfg.guide_title
    if soup.title and soup.title.get_text(strip=True):
        section_title = normalize_text(soup.title.get_text(" ", strip=True))

    return Section(slug=cfg.slug, url=cfg.url, title=section_title, chapters=chapters)


def find_content(soup: BeautifulSoup, site: str = "metanit"):
    if site == "telegram":
        return soup.select_one("div#dev_page_content")
    return soup.select_one("div.item.center")


def parse_date(text: str) -> str | None:
    match = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    try:
        return datetime(year, month, day).date().isoformat()
    except ValueError:
        return None


def parse_article_meta(
    html_bytes: bytes, article_url: str, site: str = "metanit"
) -> tuple[str | None, str | None, list[str]]:
    soup = BeautifulSoup(html_bytes.decode("utf-8", "ignore"), "html.parser")
    content = find_content(soup, site)
    if content is None:
        selector = "div#dev_page_content" if site == "telegram" else "div.item.center"
        raise ScrapeError(f"{article_url}: нет {selector}")

    if site == "telegram":
        # Название статьи берётся из оглавления; даты обновления на страницах нет.
        title = None
        updated = None
    else:
        heading = content.find("h2") or content.find("h1")
        title = normalize_text(heading.get_text(" ", strip=True)) if heading else None
        date_node = content.find("div", class_="date")
        updated = parse_date(date_node.get_text(" ", strip=True)) if date_node else None

    images: list[str] = []
    seen: set[str] = set()
    for img in content.find_all("img"):
        source = img.get("src") or img.get("data-src")
        if not source or source.startswith("data:"):
            srcset = img.get("srcset")
            if srcset:
                source = srcset.split(",")[0].strip().split(" ")[0]
        if not source or source.startswith("data:"):
            continue
        absolute = urljoin(article_url, source)
        if absolute not in seen:
            seen.add(absolute)
            images.append(absolute)
    return title, updated, images


def guess_extension(url: str, content_type: str, data: bytes) -> str:
    type_map = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/gif": ".gif",
        "image/webp": ".webp",
        "image/svg+xml": ".svg",
        "image/bmp": ".bmp",
        "image/x-icon": ".ico",
        "image/vnd.microsoft.icon": ".ico",
    }
    clean_type = (content_type or "").split(";")[0].strip().lower()
    if clean_type in type_map:
        return type_map[clean_type]
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    if data.startswith(b"\x89PNG"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"GIF8"):
        return ".gif"
    if data.startswith(b"RIFF") and b"WEBP" in data[:16]:
        return ".webp"
    if b"<svg" in data[:1000].lower():
        return ".svg"
    return ".png"


def is_valid_image(data: bytes, extension: str) -> bool:
    if not data:
        return False
    if extension == ".png":
        return data.startswith(b"\x89PNG")
    if extension == ".jpg":
        return data.startswith(b"\xff\xd8\xff")
    if extension == ".gif":
        return data.startswith(b"GIF8")
    if extension == ".webp":
        return data.startswith(b"RIFF") and b"WEBP" in data[:16]
    if extension == ".bmp":
        return data.startswith(b"BM")
    if extension == ".ico":
        return data.startswith(b"\x00\x00\x01\x00")
    if extension == ".svg":
        head = data[:2000].lower()
        return b"<svg" in head or b"<?xml" in head
    return True


def image_key(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()


def find_cached_image(url: str) -> Path | None:
    key = image_key(url)
    matches = sorted(IMAGE_CACHE_DIR.glob(key + ".*"))
    return matches[0] if matches else None


def download_image(context: BrowserContext, url: str) -> Path:
    cached = find_cached_image(url)
    if cached is not None:
        return cached

    data: bytes | None = None
    content_type = ""
    try:
        response = context.request.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": ACCEPT_LANGUAGE},
            timeout=REQUEST_TIMEOUT_MS,
        )
        if response.status != 200:
            raise ScrapeError(f"HTTP {response.status}")
        data = response.body()
        content_type = response.headers.get("content-type", "")
    except Exception:  # noqa: BLE001 - fall back to urllib below
        data = http_get(url)

    extension = guess_extension(url, content_type, data)
    if not is_valid_image(data, extension):
        raise ScrapeError(f"ответ не похож на изображение: {url}")

    path = IMAGE_CACHE_DIR / f"{image_key(url)}{extension}"
    path.write_bytes(data)
    return path


def apply_limit(chapters: Iterable[Chapter], limit: int | None) -> None:
    if not limit:
        return
    remaining = limit
    for chapter in chapters:
        if remaining <= 0:
            chapter.articles = []
            continue
        chapter.articles = chapter.articles[:remaining]
        remaining -= len(chapter.articles)


def section_is_complete(section: Section, cfg: SectionConfig) -> bool:
    # Нулевые ожидания означают «число ещё не зафиксировано» — проверка пропускается.
    if cfg.expected_chapters == 0 and cfg.expected_articles == 0:
        return True
    return (
        len(section.chapters) == cfg.expected_chapters
        and section.article_count == cfg.expected_articles
    )


def scrape(
    section_slugs: str | None = None,
    limit: int | None = None,
    force: bool = False,
    download_images: bool = True,
    allow_failures: bool = False,
) -> int:
    ensure_dirs()
    started = time.time()
    if section_slugs:
        selected: list[SectionConfig] = []
        for slug in section_slugs.split(","):
            slug = slug.strip()
            if slug not in SECTIONS_BY_SLUG:
                raise SystemExit(f"Неизвестный раздел: {slug}")
            selected.append(SECTIONS_BY_SLUG[slug])
    else:
        selected = list(SECTIONS)

    full_run = section_slugs is None and limit is None
    manifest = Manifest(generated_at=iso_now())
    failures: list[dict[str, Any]] = []
    images_ok = 0
    images_failed = 0
    articles_ok = 0
    articles_failed = 0

    orphans: dict[str, list[str]] = {}

    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        # Отдельный контекст на каждый сайт: у них разные Accept-Language.
        contexts: dict[str, tuple[BrowserContext, Page]] = {}

        def session_for(site: str) -> tuple[BrowserContext, Page]:
            if site not in contexts:
                site_context = make_context(browser, site)
                contexts[site] = (site_context, site_context.new_page())
            return contexts[site]

        try:
            for cfg in selected:
                site = cfg.vault.site
                context, page = session_for(site)
                index_cache = HTML_CACHE_DIR / cfg.slug / "index.html"
                index_bytes = None if force else read_cached_html(index_cache)
                if index_bytes is None:
                    print(f"[{cfg.slug}] загрузка оглавления ...", flush=True)
                    index_bytes = fetch_html(page, cfg.url, site)
                    write_cached_html(index_cache, index_bytes)

                section = parse_index(index_bytes, cfg)
                if full_run and not section_is_complete(section, cfg):
                    raise ScrapeError(
                        f"{cfg.slug}: ожидалось {cfg.expected_chapters} глав / "
                        f"{cfg.expected_articles} статей, получено "
                        f"{len(section.chapters)} / {section.article_count}"
                    )

                apply_limit(section.chapters, limit)

                total_here = section.article_count
                done_here = 0
                for chapter in section.chapters:
                    for article in chapter.articles:
                        done_here += 1
                        cache_file = HTML_CACHE_DIR / cfg.slug / cache_name_for_file(
                            article.file, f"page-{done_here}"
                        )
                        html_bytes = None if force else read_cached_html(cache_file)
                        state = "cached" if html_bytes is not None else "fetch"
                        try:
                            if html_bytes is None:
                                html_bytes = fetch_html(page, article.url, site)
                                write_cached_html(cache_file, html_bytes)
                            title, updated, images = parse_article_meta(
                                html_bytes, article.url, site
                            )
                            if title and not article.title:
                                article.title = title
                            article.updated = updated
                            article.images = images
                            article.status = "ok"
                            articles_ok += 1
                        except Exception as exc:  # noqa: BLE001 - keep going, report at the end
                            article.status = "error"
                            article.error = str(exc)
                            articles_failed += 1
                            failures.append(
                                {"url": article.url, "error": str(exc), "stage": "article"}
                            )
                            print(f"  ! {article.url}: {exc}", flush=True)

                        if download_images and article.status == "ok":
                            failed_images: list[str] = []
                            for image_url in article.images:
                                try:
                                    download_image(context, image_url)
                                    images_ok += 1
                                except Exception as exc:  # noqa: BLE001
                                    images_failed += 1
                                    failed_images.append(image_url)
                                    failures.append(
                                        {
                                            "url": image_url,
                                            "error": str(exc),
                                            "stage": "image",
                                            "page": article.url,
                                        }
                                    )
                            article.images_failed = failed_images

                        print(
                            f"[{cfg.slug} {done_here}/{total_here}] "
                            f"{Path(article.url).name} {article.status} ({state})",
                            flush=True,
                        )
                        time.sleep(random.uniform(*PAGE_DELAY_RANGE_SECONDS))

                manifest.sections.append(section)
                print(
                    f"[{cfg.slug}] готово: {len(section.chapters)} глав, "
                    f"{section.article_count} статей",
                    flush=True,
                )
                if site == "telegram":
                    found = find_telegram_orphans(section, cfg)
                    if found:
                        orphans[cfg.slug] = found
                        print(
                            f"[{cfg.slug}] ссылки на /api/ вне оглавления ({len(found)}): "
                            + ", ".join(Path(url).name for url in found[:10])
                            + (" ..." if len(found) > 10 else ""),
                            flush=True,
                        )
        finally:
            browser.close()

    manifest.failures = failures
    if not full_run and MANIFEST_PATH.exists():
        try:
            existing = load_manifest()
        except Exception:  # noqa: BLE001 - a broken old manifest must not block a refresh
            existing = None
        if existing is not None:
            merged = {item.slug: item for item in existing.sections}
            for item in manifest.sections:
                merged[item.slug] = item
            manifest.sections = [merged[cfg.slug] for cfg in SECTIONS if cfg.slug in merged]
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report = {
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "finished_at": iso_now(),
        "duration_seconds": round(time.time() - started, 1),
        "full_run": full_run,
        "sections": len(selected),
        "articles_ok": articles_ok,
        "articles_failed": articles_failed,
        "images_ok": images_ok,
        "images_failed": images_failed,
        "failures": failures,
        "orphans": orphans,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"\nИтого: статей {articles_ok} ok / {articles_failed} ошибок, "
        f"изображений {images_ok} ok / {images_failed} ошибок.",
        flush=True,
    )
    if failures and not allow_failures:
        print(f"Ошибки записаны в {REPORT_PATH}", flush=True)
        return 1
    return 0


def load_manifest() -> Manifest:
    if not MANIFEST_PATH.exists():
        raise ScrapeError(f"Нет манифеста: {MANIFEST_PATH}. Сначала выполните scrape.")
    data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return Manifest.from_dict(data)


def main_scrape(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="mirror_metanit.py scrape")
    parser.add_argument("--sections", help="Список slug через запятую")
    parser.add_argument("--limit", type=int, help="Не более N статей на раздел")
    parser.add_argument("--force", action="store_true", help="Игнорировать кэш")
    parser.add_argument("--no-images", action="store_true", help="Не скачивать изображения")
    parser.add_argument("--allow-failures", action="store_true", help="Не падать при ошибках")
    args = parser.parse_args(argv)
    return scrape(
        section_slugs=args.sections,
        limit=args.limit,
        force=args.force,
        download_images=not args.no_images,
        allow_failures=args.allow_failures,
    )
