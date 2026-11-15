"""Tests for the static vault/section configuration."""

from __future__ import annotations

import unittest

from metanit_tool import config


class ConfigTests(unittest.TestCase):
    def test_section_slugs_unique(self) -> None:
        slugs = [section.slug for section in config.SECTIONS]
        self.assertEqual(len(slugs), len(set(slugs)))

    def test_guide_slugs_unique(self) -> None:
        slugs = [section.guide_slug for section in config.SECTIONS]
        self.assertEqual(len(slugs), len(set(slugs)))

    def test_sections_reference_known_vaults(self) -> None:
        for section in config.SECTIONS:
            self.assertIn(section.vault, config.VAULTS)

    def test_guide_folders_unique_per_vault(self) -> None:
        seen: set[tuple[str, str]] = set()
        for section in config.SECTIONS:
            key = (section.vault.folder, section.folder.lower())
            self.assertNotIn(key, seen)
            seen.add(key)

    def test_vault_totals(self) -> None:
        self.assertEqual(len(config.sections_for_vault(config.CSHARP_VAULT)), 11)
        self.assertEqual(len(config.sections_for_vault(config.WEB_VAULT)), 3)
        self.assertEqual(len(config.sections_for_vault(config.TELEGRAM_VAULT)), 1)
        # 807 статей / 129 глав metanit + 124 статьи / 14 глав Telegram.
        self.assertEqual(config.TOTAL_ARTICLES, 807 + 124)
        self.assertEqual(config.TOTAL_CHAPTERS, 129 + 14)

    def test_web_guides(self) -> None:
        expected = {
            "javascript": ("01 - Руководство по JavaScript", 31, 193),
            "typescript": ("02 - Руководство по TypeScript", 6, 38),
            "react": ("03 - Руководство по React", 6, 36),
        }
        for slug, (folder, chapters, articles) in expected.items():
            cfg = config.SECTIONS_BY_SLUG[slug]
            self.assertEqual(cfg.vault, config.WEB_VAULT)
            self.assertEqual(cfg.folder, folder)
            self.assertEqual(cfg.expected_chapters, chapters)
            self.assertEqual(cfg.expected_articles, articles)

    def test_root_moc_names(self) -> None:
        names = [vault.root_moc_name for vault in config.VAULTS]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(config.CSHARP_VAULT.root_moc_name, "00 - CSharp and .NET.md")
        self.assertEqual(config.WEB_VAULT.root_moc_name, "00 - Web Development.md")


if __name__ == "__main__":
    unittest.main()
