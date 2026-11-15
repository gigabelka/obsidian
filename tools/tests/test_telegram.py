"""Тесты разбора оглавления и конвертации статей core.telegram.org/api."""

from __future__ import annotations

import unittest

from metanit_tool import config
from metanit_tool.converter import convert_article
from metanit_tool.models import ArticleRef
from metanit_tool.scraper import (
    ScrapeError,
    parse_telegram_index,
    telegram_article_file,
    telegram_article_url,
)

BASE = "https://core.telegram.org"
ANCHOR = '<a class="anchor" name="{0}" href="#{0}"><i class="anchor-icon"></i></a>'


def heading(level: int, anchor: str, inner: str) -> str:
    return f"<h{level}>{ANCHOR.format(anchor)}{inner}</h{level}>"


INDEX_HTML = f"""<!doctype html><html><head><title>Telegram APIs</title></head><body>
<div id="dev_page_content">
{heading(3, "bot-api", "Bot API")}
{heading(4, "bot-docs", '<a href="/bots/api">Bot API docs</a>')}
{heading(2, "gateway-api", "Gateway API")}
{heading(3, "telegram-api", "Telegram API")}
<ul><li><a href="#getting-started">Getting Started</a></li></ul>
{heading(3, "getting-started", "Getting started")}
{heading(4, "creating", '<a href="/api/obtaining_api_id">Creating an application</a>')}
{heading(4, "auth", '<a href="/api/auth">User authorization</a>')}
{heading(4, "dup", '<a href="/api/auth#sending-a-verification-code">Duplicate</a>')}
{heading(4, "guidelines", '<a href="/mtproto/security_guidelines">Security guidelines</a>')}
{heading(3, "security", "Security")}
{heading(4, "video", '<a href="/api/end-to-end/video-calls">E2E in calls</a>')}
{heading(3, "api-methods", "API methods")}
{heading(4, "methods", '<a href="/methods">Available method list</a>')}
{heading(3, "managed-bots", '<a href="/api/bots/managed-bots">Managed bots</a>')}
{heading(4, "commands", '<a href="/api/bots/commands">Commands</a>')}
</div></body></html>""".encode("utf-8")


def telegram_cfg() -> config.SectionConfig:
    return config.SECTIONS_BY_SLUG["telegram"]


class TelegramConfigTests(unittest.TestCase):
    def test_vault(self) -> None:
        vault = config.TELEGRAM_VAULT
        self.assertIn(vault, config.VAULTS)
        self.assertEqual(vault.site, "telegram")
        self.assertEqual(vault.folder, "Telegram API")
        self.assertEqual(vault.root_moc_name, "00 - Telegram API.md")
        self.assertEqual(vault.source_url, "https://core.telegram.org/api")

    def test_section(self) -> None:
        cfg = telegram_cfg()
        self.assertEqual(cfg.vault, config.TELEGRAM_VAULT)
        self.assertEqual(cfg.guide_slug, "telegram-api")
        self.assertEqual(config.sections_for_vault(config.TELEGRAM_VAULT), (cfg,))


class TelegramUrlTests(unittest.TestCase):
    def test_article_url(self) -> None:
        self.assertEqual(
            telegram_article_url("/api/auth#anchor", f"{BASE}/api"), f"{BASE}/api/auth"
        )
        self.assertEqual(
            telegram_article_url("../api/bots/ai", f"{BASE}/api/auth"), f"{BASE}/api/bots/ai"
        )

    def test_non_article_links(self) -> None:
        for href in ("#local", "/method/auth.sendCode", "/api", "/api.md", "/mtproto/x"):
            self.assertIsNone(telegram_article_url(href, f"{BASE}/api"), href)
        self.assertIsNone(telegram_article_url("https://telegram.org/api/x", f"{BASE}/api"))

    def test_cache_file_names_are_unique(self) -> None:
        self.assertEqual(telegram_article_file(f"{BASE}/api/auth"), "auth")
        self.assertEqual(telegram_article_file(f"{BASE}/api/bots/ai"), "bots__ai")
        self.assertNotEqual(
            telegram_article_file(f"{BASE}/api/ai"), telegram_article_file(f"{BASE}/api/bots/ai")
        )


class TelegramIndexTests(unittest.TestCase):
    def test_parse_index(self) -> None:
        section = parse_telegram_index(INDEX_HTML, telegram_cfg())
        titles = [chapter.title for chapter in section.chapters]
        # «API methods» содержит только внешние ссылки и отбрасывается.
        self.assertEqual(titles, ["Getting started", "Security", "Managed bots"])
        self.assertEqual([chapter.number for chapter in section.chapters], [1, 2, 3])

        urls = [
            [article.url for article in chapter.articles] for chapter in section.chapters
        ]
        self.assertEqual(
            urls,
            [
                [f"{BASE}/api/obtaining_api_id", f"{BASE}/api/auth"],
                [f"{BASE}/api/end-to-end/video-calls"],
                [f"{BASE}/api/bots/managed-bots", f"{BASE}/api/bots/commands"],
            ],
        )
        self.assertEqual(section.chapters[2].articles[0].title, "Managed bots")
        self.assertEqual(section.chapters[1].articles[0].file, "end-to-end__video-calls")

    def test_blocks_before_telegram_api_are_skipped(self) -> None:
        section = parse_telegram_index(INDEX_HTML, telegram_cfg())
        all_urls = {a.url for c in section.chapters for a in c.articles}
        self.assertFalse(any("/bots/api" in url for url in all_urls))

    def test_missing_content_raises(self) -> None:
        with self.assertRaises(ScrapeError):
            parse_telegram_index(b"<html><body></body></html>", telegram_cfg())


ARTICLE_URL = f"{BASE}/api/updates"
ARTICLE_HTML = f"""<html><body><div id="dev_page_content"><!-- scroll_nav -->
<p>See <a href="/api/auth">auth</a>, <a href="/method/auth.sendCode">sendCode</a>
and <a href="#code-types">types</a>.</p>
{heading(3, "code-types", "Code types")}
{heading(4, "sub", "Sub")}
<pre><code><a href='/constructor/auth.sentCode'>auth.sentCode</a>#5e002502 type:<a href='/type/auth.SentCodeType'>auth.SentCodeType</a> = Vector&lt;int&gt;;</code></pre>
<p><a href="#missing">gone</a></p>
<img src="/file/1/2/abc" alt="Pic">
</div></body></html>""".encode("utf-8")


class TelegramConverterTests(unittest.TestCase):
    def convert(self):
        article = ArticleRef(url=ARTICLE_URL, file="updates", title="Handling updates")
        url_to_note = {f"{BASE}/api/auth": "Telegram API/01 - A/01.01 - Auth"}
        image_map = {f"{BASE}/file/1/2/abc": "_attachments/telegram-api/abc.png"}
        return convert_article(ARTICLE_HTML, article, url_to_note, image_map, site="telegram")

    def test_title_comes_from_toc(self) -> None:
        self.assertEqual(self.convert().title, "Handling updates")

    def test_comment_and_anchors_removed(self) -> None:
        markdown = self.convert().markdown
        self.assertNotIn("scroll_nav", markdown)
        self.assertNotIn("anchor", markdown)

    def test_heading_levels_start_at_h2(self) -> None:
        markdown = self.convert().markdown
        self.assertIn("\n## Code types\n", markdown)
        self.assertIn("\n### Sub\n", markdown)

    def test_tl_code_has_no_links(self) -> None:
        markdown = self.convert().markdown
        self.assertIn(
            "```tl\nauth.sentCode#5e002502 type:auth.SentCodeType = Vector<int>;\n```",
            markdown,
        )
        self.assertNotIn("<a href", markdown)

    def test_links(self) -> None:
        markdown = self.convert().markdown
        # Статья /api/* из vault'а — wikilink.
        self.assertIn("[[Telegram API/01 - A/01.01 - Auth|auth]]", markdown)
        # Страницы вне зеркала остаются внешними абсолютными ссылками.
        self.assertIn("(https://core.telegram.org/method/auth.sendCode)", markdown)
        # Якорь на раздел той же страницы.
        self.assertIn("[[#Code types|types]]", markdown)
        # Якорь без заголовка превращается в обычный текст.
        self.assertIn("gone", markdown)
        self.assertNotIn("](#missing)", markdown)

    def test_image_embed(self) -> None:
        self.assertIn("![[_attachments/telegram-api/abc.png|Pic]]", self.convert().markdown)


if __name__ == "__main__":
    unittest.main()
