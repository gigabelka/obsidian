from __future__ import annotations

import unittest

from metanit_tool.converter import (
    cleanup_markdown,
    convert_article,
    escape_literal_html,
)
from metanit_tool.models import ArticleRef
from metanit_tool.vault import sanitize_filename

ARTICLE_URL = "https://metanit.com/sharp/tutorial/1.1.php"


def article_html() -> bytes:
    return b"""<!doctype html><html><body>
    <div class="item center menC">
      <h1>Chapter heading</h1>
      <h2>Test title</h2>
      <div class="date">\xd0\x9f\xd0\xbe\xd1\x81\xd0\xbb\xd0\xb5\xd0\xb4\xd0\xbd\xd0\xb5\xd0\xb5 \xd0\xbe\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb2\xd0\xbb\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5: 12.11.2025</div>
      <p>Use <code>Foo()</code> and <span class="b">bold</span> and <span class="ii">italic</span>.</p>
      <pre class="brush:c#;">class A { }</pre>
      <div class="console"><pre class="consoletext">Hello</pre></div>
      <div class="question"><h3>\xd0\x92\xd0\xbe\xd0\xbf\xd1\x80\xd0\xbe\xd1\x81 1</h3><p>Q?</p><pre class="brush:c#;">var x = 1;</pre></div>
      <img src="./pics/a.png" alt="Picture">
      <a href="./2.2.php">Next article</a>
      <div class="dop socialtop"><a href="../questions/1.1.php">\xd0\x92\xd0\xbe\xd0\xbf\xd1\x80\xd0\xbe\xd1\x81\xd1\x8b \xd0\xb4\xd0\xbb\xd1\x8f \xd1\x81\xd0\xb0\xd0\xbc\xd0\xbe\xd0\xbf\xd1\x80\xd0\xbe\xd0\xb2\xd0\xb5\xd1\x80\xd0\xba\xd0\xb8</a></div>
    </div>
    </body></html>"""


class SanitizerTests(unittest.TestCase):
    def test_hash_in_title(self) -> None:
        result = sanitize_filename("Язык C# и .NET")
        self.assertEqual(result, "Язык CSharp и .NET")

    def test_angle_brackets(self) -> None:
        self.assertEqual(sanitize_filename("Список List<T>"), "Список List(T)")

    def test_slash(self) -> None:
        self.assertEqual(
            sanitize_filename("Собеседование на позицию junior/middle developer"),
            "Собеседование на позицию junior-middle developer",
        )

    def test_colon_and_question(self) -> None:
        result = sanitize_filename("Проверка на null, операторы ?. и ??")
        self.assertNotIn("?", result)
        self.assertIn("？", result)

    def test_reserved_name(self) -> None:
        self.assertEqual(sanitize_filename("CON"), "_CON")

    def test_empty(self) -> None:
        self.assertEqual(sanitize_filename("   "), "Без названия")


class ConverterTests(unittest.TestCase):
    def convert(self):
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="TOC title")
        image_url = "https://metanit.com/sharp/tutorial/pics/a.png"
        next_url = "https://metanit.com/sharp/tutorial/2.2.php"
        return convert_article(
            article_html(),
            article,
            {next_url: "guide/chapter/02.02 - Next"},
            {image_url: "_attachments/tutorial/abcd-a.png"},
        )

    def test_metadata(self) -> None:
        converted = self.convert()
        self.assertEqual(converted.title, "TOC title")
        self.assertEqual(converted.updated, "2025-11-12")

    def test_toc_title_wins_over_section_heading(self) -> None:
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="TOC title")
        html = b"""<html><body><div class="item center">
        <h1>Chapter group</h1><h2>Section heading</h2><p>Body text</p>
        </div></body></html>"""
        converted = convert_article(html, article, {}, {})
        self.assertEqual(converted.title, "TOC title")
        self.assertNotIn("Chapter group", converted.markdown)
        self.assertNotIn("Section heading", converted.markdown)

    def test_h1_article_keeps_h2_section(self) -> None:
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="Article title")
        html = b"""<html><body><div class="item center">
        <h1>Article title</h1><h2>Section heading</h2><p>Body text</p>
        </div></body></html>"""
        converted = convert_article(html, article, {}, {})
        self.assertEqual(converted.title, "Article title")
        self.assertNotIn("# Article title", converted.markdown)
        self.assertIn("## Section heading", converted.markdown)

    def test_malformed_heading_and_span_are_repaired(self) -> None:
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="Работа с модулями")
        html = """<html><body><div class="item center">
        <h2Работа с модулями</h2>
        <p>Первый абзац со <spn class="b">словом</span>.</p>
        <p>Второй абзац.</p>
        </div></body></html>""".encode("utf-8")
        markdown = convert_article(html, article, {}, {}).markdown
        self.assertIn("**словом**", markdown)
        self.assertIn("\n\nВторой абзац.", markdown)

    def test_code_languages(self) -> None:
        markdown = self.convert().markdown
        self.assertIn("```csharp\nclass A { }\n```", markdown)
        self.assertIn("```text\nHello\n```", markdown)

    def test_inline_formatting(self) -> None:
        markdown = self.convert().markdown
        self.assertIn("`Foo()`", markdown)
        self.assertIn("**bold**", markdown)
        self.assertIn("*italic*", markdown)

    def test_question_callout(self) -> None:
        markdown = self.convert().markdown
        self.assertIn("> [!question] Вопрос 1", markdown)
        self.assertIn("> ```csharp", markdown)
        self.assertIn("> var x = 1;", markdown)

    def test_image_and_internal_link(self) -> None:
        markdown = self.convert().markdown
        self.assertIn("![[_attachments/tutorial/abcd-a.png|Picture]]", markdown)
        self.assertIn("[[guide/chapter/02.02 - Next|Next article]]", markdown)

    def test_extra_materials_link(self) -> None:
        converted = self.convert()
        self.assertIn("## Дополнительные материалы", converted.markdown)
        self.assertIn("https://metanit.com/sharp/questions/1.1.php", converted.markdown)

    def test_long_fence_for_backticks_in_code(self) -> None:
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="t")
        html = b"""<html><body><div class="item center"><h2>T</h2>
        <pre class="brush:c#;">text ``` inside</pre></div></body></html>"""
        markdown = convert_article(html, article, {}, {}).markdown
        self.assertIn("````csharp", markdown)
        self.assertIn("text ``` inside", markdown)

    def test_code_with_generic_types_is_preserved(self) -> None:
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="t")
        html = b"""<html><body><div class="item center"><h2>T</h2>
        <pre class="brush:c#;">var words = new Dictionary<string, string>()</pre>
        </div></body></html>"""
        markdown = convert_article(html, article, {}, {}).markdown
        self.assertIn("Dictionary<string, string>", markdown)
        self.assertIn("```csharp", markdown)

    def test_literal_html_in_prose_is_escaped(self) -> None:
        article = ArticleRef(url=ARTICLE_URL, file="1.1.php", title="t")
        html = b"""<html><body><div class="item center"><h2>T</h2>
        <p>A tag &lt;span&gt; in prose.</p>
        <pre class="brush:xml;">&lt;span&gt;x&lt;/span&gt;</pre>
        </div></body></html>"""
        markdown = convert_article(html, article, {}, {}).markdown
        self.assertIn("&lt;span>", markdown)
        self.assertIn("```xml\n<span>x</span>\n```", markdown)

    def test_cleanup_preserves_code(self) -> None:
        source = "```csharp\nline with trailing   \n\n\nnext\n```\n\n\n\nprose\n"
        cleaned = cleanup_markdown(source)
        self.assertIn("line with trailing   ", cleaned)
        self.assertIn("\n\n\nnext", cleaned)
        self.assertNotIn("\n\n\n\nprose", cleaned)

    def test_escape_literal_html(self) -> None:
        source = (
            "Use <span> and <https://example.com> and <sup>2</sup>.\n\n"
            "```xml\n<span>code</span>\n```\n\n"
            "Inline `<span>` stays.\n"
        )
        escaped = escape_literal_html(source)
        self.assertIn("&lt;span>", escaped)
        self.assertIn("<https://example.com>", escaped)
        self.assertIn("<sup>2</sup>", escaped)
        self.assertIn("```xml\n<span>code</span>\n```", escaped)
        self.assertIn("`<span>`", escaped)

    def test_indented_code_fence_is_preserved(self) -> None:
        source = (
            "- item\n\n"
            "  ```csharp\n"
            "  bool c = a < b;   \n"
            "\n"
            "  ```\n\n"
            "prose <span>\n"
        )
        escaped = escape_literal_html(source)
        self.assertIn("bool c = a < b;", escaped)
        self.assertIn("prose &lt;span>", escaped)
        cleaned = cleanup_markdown(source)
        self.assertIn("  bool c = a < b;   \n", cleaned)


if __name__ == "__main__":
    unittest.main()
