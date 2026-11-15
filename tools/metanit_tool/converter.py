"""HTML -> Markdown conversion tuned for Obsidian."""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment
from markdownify import MarkdownConverter

from .config import BRUSH_LANGUAGES, CONSOLE_CLASSES
from .models import ArticleRef
from .scraper import normalize_text, parse_date

KNOWN_TAGS = {
    "p", "span", "pre", "code", "div", "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "a", "img", "strong", "b", "em", "i", "u", "s", "del",
    "blockquote", "br", "hr", "sub", "sup", "table", "thead", "tbody", "tr",
    "th", "td", "caption", "figure", "figcaption", "dl", "dt", "dd", "kbd",
    "small", "mark", "q", "cite", "abbr", "time", "address", "article",
    "section", "aside", "header", "footer", "nav", "main", "details", "summary",
}


@dataclass
class ConvertedArticle:
    title: str
    updated: str | None
    markdown: str
    extra_links: list[tuple[str, str]] = field(default_factory=list)
    unknown_brushes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def normalize_url(url: str) -> str:
    return url.split("#", 1)[0].strip()


def sanitize_alias(text: str) -> str:
    text = normalize_text(text)
    return text.replace("|", "-").replace("]", ")").replace("[", "(")


def fence_for(code: str) -> str:
    longest = max((len(run) for run in re.findall(r"`+", code)), default=0)
    return "`" * max(3, longest + 1)


def _detect_code_language(attrs: str, unknown: list[str]) -> tuple[str, bool]:
    lower = attrs.lower()
    if "consoletext" in lower or 'class="sh"' in lower or re.search(
        r'class\s*=\s*"[^"]*\bsh\b', lower
    ):
        return "text", True
    match = re.search(r"brush:\s*([^;\"]+)", attrs, re.IGNORECASE)
    if match:
        brush = match.group(1).strip().lower()
        language = BRUSH_LANGUAGES.get(brush)
        if language is None:
            unknown.append(brush)
            return "", False
        return language, False
    return "", False


def _clean_code(inner: str, console: bool, language: str, strip_links: bool = False) -> str:
    inner = re.sub(r"<br\s*/?>", "\n", inner, flags=re.IGNORECASE)
    inner = re.sub(r"</?code\b[^>]*>", "", inner, flags=re.IGNORECASE)
    if strip_links:
        # Telegram оборачивает имена типов в TL-схемах в <a href='/constructor/...'>.
        inner = re.sub(r"</?a\b[^>]*>", "", inner, flags=re.IGNORECASE)
    if console:
        inner = re.sub(r"<span\b[^>]*>", "", inner, flags=re.IGNORECASE)
        inner = re.sub(r"</span\s*>", "", inner, flags=re.IGNORECASE)
    elif language not in {"xml", "html", "cshtml"}:
        inner = re.sub(r"<span\b[^>]*(?:style|class)=[^>]*>", "", inner, flags=re.IGNORECASE)
        inner = re.sub(r"</span\s*>", "", inner, flags=re.IGNORECASE)
    inner = html_lib.unescape(inner)
    inner = inner.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    if inner.startswith("\n"):
        inner = inner[1:]
    if inner.endswith("\n"):
        inner = inner[:-1]
    return inner


def _detect_telegram_language(attrs: str, inner: str) -> str:
    """Язык блока кода на core.telegram.org: ``language-*`` или TL-схема."""
    match = re.search(r"language-([A-Za-z0-9+#_-]+)", attrs + " " + inner[:200])
    if match:
        return match.group(1).lower()
    # TL-схема: ссылки на /constructor/, /method/ или /type/ внутри кода.
    if re.search(r"""href=['"]/(?:constructor|method|type)/""", inner):
        return "tl"
    return ""


def _extract_code_blocks(
    html_text: str, site: str = "metanit"
) -> tuple[str, list[dict[str, str]], list[str]]:
    """Pull <pre> blocks out of the raw HTML.

    BeautifulSoup parses unescaped generic types such as
    ``Dictionary<string, string>`` as tags and corrupts the code. Extracting
    the raw pre-content first preserves the code exactly.
    """
    blocks: list[dict[str, str]] = []
    unknown: list[str] = []

    if site != "telegram":
        # metanit occasionally emits the tag name as "class=..." (missing <span).
        html_text = re.sub(r'<class="([^"]*)">', r'<span class="\1">', html_text)
        html_text = re.sub(r'</class="[^"]*">', "</span>", html_text)

    pattern = re.compile(r"<pre\b([^>]*)>(.*?)</pre\s*>", re.DOTALL | re.IGNORECASE)

    def replace(match: re.Match[str]) -> str:
        attrs = match.group(1)
        inner = match.group(2)
        if site == "telegram":
            language, console = _detect_telegram_language(attrs, inner), False
            code = _clean_code(inner, console, language, strip_links=True)
        else:
            language, console = _detect_code_language(attrs, unknown)
            code = _clean_code(inner, console, language)
        index = len(blocks)
        blocks.append({"language": language, "code": code})
        return f'<pre data-code-id="{index}"></pre>'

    return pattern.sub(replace, html_text), blocks, unknown


class ObsidianConverter(MarkdownConverter):
    code_blocks: list[dict[str, str]] = []

    def convert_pre(self, el, text, parent_tags):
        code_id = el.get("data-code-id")
        if code_id is not None:
            try:
                block = self.code_blocks[int(code_id)]
            except (ValueError, IndexError):
                block = None
            if block is not None:
                code = block["code"]
                language = block["language"]
            else:
                code = el.get_text()
                language = ""
        else:
            code = el.get_text()
            code = code.replace("\r\n", "\n").replace("\r", "\n")
            language = (el.get("data-lang") or "").strip().lower()

        if code.startswith("\n"):
            code = code[1:]
        if code.endswith("\n"):
            code = code[:-1]
        if not code.strip():
            return ""
        if language and not re.fullmatch(r"[a-z0-9+#_-]+", language):
            language = ""
        fence = fence_for(code)
        return f"\n\n{fence}{language}\n{code}\n{fence}\n\n"

    def convert_div(self, el, text, parent_tags):
        if el.get("data-callout") == "question":
            title = sanitize_alias(el.get("data-callout-title") or "Вопрос")
            body = (text or "").strip("\n")
            lines = [f"> [!question] {title}"]
            if body:
                lines.append(">")
                for line in body.split("\n"):
                    lines.append("> " + line if line.strip() else ">")
            return "\n\n" + "\n".join(lines) + "\n\n"
        return super().convert_div(el, text, parent_tags)

    def convert_img(self, el, text, parent_tags):
        vault_src = el.get("data-vault-src")
        alt = sanitize_alias(el.get("alt") or "")
        if vault_src:
            return f"![[{vault_src}|{alt}]]" if alt else f"![[{vault_src}]]"
        return super().convert_img(el, text, parent_tags)

    def convert_a(self, el, text, parent_tags):
        vault_path = el.get("data-vault-path")
        label = sanitize_alias(text or "")
        if vault_path:
            return f"[[{vault_path}|{label}]]" if label else f"[[{vault_path}]]"
        return super().convert_a(el, text, parent_tags)

    def convert_span(self, el, text, parent_tags):
        classes = set(el.get("class") or [])
        if classes & {"b", "bb"}:
            return f"**{text}**" if text else ""
        if "ii" in classes:
            return f"*{text}*" if text else ""
        return text

    def convert_sup(self, el, text, parent_tags):
        return f"<sup>{text}</sup>" if text else ""

    def convert_sub(self, el, text, parent_tags):
        return f"<sub>{text}</sub>" if text else ""


def cleanup_markdown(markdown: str) -> str:
    lines = markdown.split("\n")
    output: list[str] = []
    fence: str | None = None
    blank_run = 0

    for line in lines:
        match = re.match(r"^(\s*)(`{3,})(.*)$", line)
        if fence is None and match:
            fence = match.group(2)
            output.append(line)
            blank_run = 0
            continue
        if fence is not None:
            if match and match.group(2) == fence and not match.group(3).strip():
                fence = None
            output.append(line)
            continue
        line = line.replace("\xa0", " ").rstrip()
        if line:
            blank_run = 0
            output.append(line)
        else:
            blank_run += 1
            if blank_run <= 1:
                output.append("")

    while output and not output[0]:
        output.pop(0)
    while output and not output[-1]:
        output.pop()
    return "\n".join(output) + "\n"


_ALLOWED_HTML_RE = re.compile(r"</?(?:sup|sub)>", re.IGNORECASE)
_AUTOLINK_RE = re.compile(
    r"<https?://[^>\s]+>|<mailto:[^>\s]+>|<[^<>\s]+@[^<>\s]+>", re.IGNORECASE
)


def _escape_html_segment(segment: str) -> str:
    placeholders: dict[str, str] = {}

    def protect(match: re.Match[str]) -> str:
        key = f"\x00PROTECTED{len(placeholders)}\x00"
        placeholders[key] = match.group(0)
        return key

    segment = _ALLOWED_HTML_RE.sub(protect, segment)
    segment = _AUTOLINK_RE.sub(protect, segment)
    segment = segment.replace("<", "&lt;")
    for key, value in placeholders.items():
        segment = segment.replace(key, value)
    return segment


def escape_literal_html(markdown: str) -> str:
    """Escape literal tags in prose while keeping code and generated HTML intact.

    Source articles discuss HTML/XML tags, and metanit stores them as ``&lt;span&gt;``.
    After unescaping they would look like raw HTML to Obsidian and disappear.
    """
    output: list[str] = []
    fence: str | None = None
    for line in markdown.split("\n"):
        stripped = re.sub(r"^(?:>\s?)+", "", line)
        match = re.match(r"^(\s*)(`{3,})(.*)$", stripped)
        if fence is None and match:
            fence = match.group(2)
            output.append(line)
            continue
        if fence is not None:
            if match and match.group(2) == fence and not match.group(3).strip():
                fence = None
            output.append(line)
            continue
        parts = re.split(r"(`+[^`\n]*`+)", line)
        for index in range(0, len(parts), 2):
            parts[index] = _escape_html_segment(parts[index])
        output.append("".join(parts))
    return "\n".join(output)


def _extract_extra_links(content, article_url: str) -> list[tuple[str, str]]:
    links: list[tuple[str, str]] = []
    seen: set[str] = set()
    for block in content.find_all("div", class_="dop"):
        for link in block.find_all("a", href=True):
            title = normalize_text(link.get_text(" ", strip=True))
            url = urljoin(article_url, link["href"])
            if title and url not in seen:
                seen.add(url)
                links.append((title, url))
        block.decompose()
    return links


def _prepare(content, article_url: str, url_to_note: dict[str, str], image_map: dict[str, str]):
    unknown_brushes: list[str] = []

    for pre in content.find_all("pre"):
        if pre.get("data-code-id") is not None:
            continue
        classes = [str(item) for item in (pre.get("class") or [])]
        language = ""
        for css_class in classes:
            match = re.fullmatch(r"brush:\s*([^;]+)\s*;?", css_class.strip())
            if match:
                brush = match.group(1).strip().lower()
                mapped = BRUSH_LANGUAGES.get(brush)
                if mapped:
                    language = mapped
                else:
                    unknown_brushes.append(brush)
                break
        if any(css_class in CONSOLE_CLASSES for css_class in classes) or pre.find_parent(
            "div", class_="console"
        ):
            language = "text"
        pre["data-lang"] = language

        for br in pre.find_all("br"):
            br.replace_with("\n")
        for span in pre.find_all("span"):
            span.unwrap()

    for span in content.find_all("span"):
        if span.find_parent("pre"):
            continue
        classes = set(span.get("class") or [])
        if classes & {"b", "bb"}:
            span.name = "strong"
            span.attrs = {}
        elif "ii" in classes:
            span.name = "em"
            span.attrs = {}

    for question in content.find_all("div", class_="question"):
        heading = question.find("h3")
        title = normalize_text(heading.get_text(" ", strip=True)) if heading else "Вопрос"
        if heading:
            heading.decompose()
        question["data-callout"] = "question"
        question["data-callout-title"] = title

    # markdownify needs a header row; metanit often uses plain <td> in the first row.
    for table in content.find_all("table"):
        first_row = table.find("tr")
        if first_row is not None and first_row.find("th") is None:
            for cell in first_row.find_all("td"):
                cell.name = "th"

    _map_images(content, article_url, image_map)
    _map_links(content, article_url, url_to_note)

    return unknown_brushes


def _map_images(content, article_url: str, image_map: dict[str, str]) -> None:
    for image in content.find_all("img"):
        source = image.get("src") or image.get("data-src")
        if not source:
            srcset = image.get("srcset")
            if srcset:
                source = srcset.split(",")[0].strip().split(" ")[0]
        if not source or source.startswith("data:"):
            image.decompose()
            continue
        absolute = urljoin(article_url, source)
        image["src"] = absolute
        vault_path = image_map.get(absolute)
        if vault_path:
            image["data-vault-src"] = vault_path


def _map_links(
    content,
    article_url: str,
    url_to_note: dict[str, str],
    anchors: dict[str, str] | None = None,
) -> None:
    """Проставляет ``data-vault-path`` ссылкам на заметки vault'а.

    ``anchors`` (``id`` → текст заголовка) включает режим Telegram: ссылки вида
    ``#id`` на той же странице превращаются в ``[[#Заголовок|текст]]``, а если
    заголовок для ссылки не найден или в нём есть символы, ломающие wikilink,
    остаётся просто текст.
    """
    for link in content.find_all("a", href=True):
        href = link["href"]
        if href.startswith("#"):
            if anchors is None:
                continue
            heading = anchors.get(href[1:])
            if heading and not re.search(r"[#|^\[\]:]", heading):
                link["data-vault-path"] = f"#{heading}"
            else:
                link.unwrap()
            continue
        absolute = normalize_url(urljoin(article_url, href))
        vault_path = url_to_note.get(absolute)
        if vault_path:
            link["data-vault-path"] = vault_path
        link["href"] = absolute


def _prepare_telegram(
    content, article_url: str, url_to_note: dict[str, str], image_map: dict[str, str]
) -> None:
    """Подготовка ``div#dev_page_content`` страницы core.telegram.org."""
    for comment in content.find_all(string=lambda node: isinstance(node, Comment)):
        comment.extract()
    for selector in ("div.llm-hint", "script", "style"):
        for node in content.select(selector):
            node.decompose()

    # Карта «якорь → текст заголовка» нужна для ссылок на разделы той же страницы.
    anchors: dict[str, str] = {}
    headings = content.find_all(re.compile(r"^h[1-6]$"))
    for heading in headings:
        anchor_nodes = heading.select("a.anchor")
        text_source = BeautifulSoup(str(heading), "html.parser")
        for node in text_source.select("a.anchor"):
            node.decompose()
        text = normalize_text(text_source.get_text(" ", strip=True))
        for node in anchor_nodes:
            name = node.get("name") or node.get("id")
            if name and text:
                anchors[str(name)] = text
            node.decompose()

    # Минимальный уровень заголовка в статье становится `##` (`#` — название заметки).
    if headings:
        shift = 2 - min(int(heading.name[1]) for heading in headings)
        for heading in headings:
            heading.name = f"h{min(6, max(2, int(heading.name[1]) + shift))}"

    for table in content.find_all("table"):
        first_row = table.find("tr")
        if first_row is not None and first_row.find("th") is None:
            for cell in first_row.find_all("td"):
                cell.name = "th"

    _map_images(content, article_url, image_map)
    _map_links(content, article_url, url_to_note, anchors=anchors)


def _convert_telegram_article(
    html_bytes: bytes,
    article: ArticleRef,
    url_to_note: dict[str, str],
    image_map: dict[str, str],
) -> ConvertedArticle:
    html_text, code_blocks, _ = _extract_code_blocks(
        html_bytes.decode("utf-8", "ignore"), site="telegram"
    )
    soup = BeautifulSoup(html_text, "html.parser")
    content = soup.select_one("div#dev_page_content")
    if content is None:
        raise ValueError(f"{article.url}: нет div#dev_page_content")

    _prepare_telegram(content, article.url, url_to_note, image_map)

    converter = ObsidianConverter(
        heading_style="ATX",
        bullets="-",
        strong_em_symbol="*",
    )
    converter.code_blocks = code_blocks
    markdown = cleanup_markdown(converter.convert(str(content)))
    markdown = escape_literal_html(markdown)

    unknown_tags = sorted({tag.name for tag in content.find_all(True)} - KNOWN_TAGS)
    warnings = []
    if unknown_tags:
        warnings.append("unknown tags: " + ", ".join(unknown_tags))

    return ConvertedArticle(
        title=article.title,
        updated=article.updated,
        markdown=markdown,
        warnings=warnings,
    )


def convert_article(
    html_bytes: bytes,
    article: ArticleRef,
    url_to_note: dict[str, str],
    image_map: dict[str, str],
    site: str = "metanit",
) -> ConvertedArticle:
    if site == "telegram":
        return _convert_telegram_article(html_bytes, article, url_to_note, image_map)

    html_text, code_blocks, unknown_brushes_from_pre = _extract_code_blocks(
        html_bytes.decode("utf-8", "ignore")
    )
    # metanit occasionally drops the ">" in heading tags (<h2Работа ...) or spells
    # "span" as "spn"; both break the HTML tree in prose, so repair them after the
    # <pre> blocks have been extracted.
    html_text = re.sub(r"<(h[1-6])(?=[^\s>/])", r"<\1>", html_text, flags=re.IGNORECASE)
    html_text = re.sub(r"<spn(?=[\s>])", "<span", html_text, flags=re.IGNORECASE)
    soup = BeautifulSoup(html_text, "html.parser")
    content = soup.select_one("div.item.center")
    if content is None:
        raise ValueError(f"{article.url}: нет div.item.center")

    date_node = content.find("div", class_="date")
    updated = parse_date(date_node.get_text(" ", strip=True)) if date_node else article.updated

    # The TOC title is the canonical article name. The page may use h1 for the
    # article and h2 for a subsection, h2 for the article, or h1 only.
    h1 = content.find("h1")
    h2 = content.find("h2")
    h1_text = normalize_text(h1.get_text(" ", strip=True)) if h1 is not None else ""
    h2_text = normalize_text(h2.get_text(" ", strip=True)) if h2 is not None else ""
    toc_title = normalize_text(article.title)

    title = article.title or h1_text or h2_text
    remove_h1 = h1 is not None
    remove_h2 = h2 is not None
    if h1_text and toc_title and h1_text == toc_title:
        # h1 is the article; h2 (if any) is a real section heading.
        remove_h2 = False
    # In all other cases both the chapter-level h1 and the article-level h2
    # are chrome and are removed from the body.

    if h1 is not None and remove_h1:
        h1.decompose()
    if h2 is not None and remove_h2:
        h2.decompose()

    extra_links = _extract_extra_links(content, article.url)

    for selector in ("div.date", "div.socBlock", "div.nav", "style", "script"):
        for node in content.select(selector):
            node.decompose()
    for node in content.find_all("div"):
        node_id = node.get("id") or ""
        if node_id.startswith("yandex"):
            node.decompose()

    unknown_brushes = _prepare(content, article.url, url_to_note, image_map)
    unknown_brushes = unknown_brushes_from_pre + [
        brush for brush in unknown_brushes if brush not in unknown_brushes_from_pre
    ]

    converter = ObsidianConverter(
        heading_style="ATX",
        bullets="-",
        strong_em_symbol="*",
    )
    converter.code_blocks = code_blocks
    markdown = converter.convert(str(content))
    markdown = cleanup_markdown(markdown)

    if extra_links:
        lines = ["## Дополнительные материалы", ""]
        for label, url in extra_links:
            lines.append(f"- [{sanitize_alias(label).replace('<', '&lt;')}]({url})")
        markdown = markdown.rstrip() + "\n\n" + "\n".join(lines) + "\n"

    markdown = escape_literal_html(markdown)

    unknown_tags = sorted(
        {tag.name for tag in content.find_all(True)} - KNOWN_TAGS
    )
    warnings = []
    if unknown_tags:
        warnings.append("unknown tags: " + ", ".join(unknown_tags))
    if unknown_brushes:
        warnings.append("unknown brushes: " + ", ".join(unknown_brushes))

    return ConvertedArticle(
        title=title or article.title,
        updated=updated,
        markdown=markdown,
        extra_links=extra_links,
        unknown_brushes=unknown_brushes,
        warnings=warnings,
    )
