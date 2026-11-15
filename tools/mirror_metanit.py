#!/usr/bin/env python
"""CLI entry point for the metanit.com -> Obsidian mirror."""

from __future__ import annotations

import argparse
import sys

from metanit_tool.scraper import scrape
from metanit_tool.vault import build_vault
from metanit_tool.verify import verify


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mirror_metanit.py",
        description=(
            "Скачивает руководства metanit.com и документацию core.telegram.org/api "
            "и собирает Obsidian-vault."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    def add_scrape_options(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--sections", help="slug'и разделов через запятую")
        sub.add_argument("--limit", type=int, help="не более N статей на раздел")
        sub.add_argument("--force", action="store_true", help="игнорировать кэш HTML")
        sub.add_argument("--no-images", action="store_true", help="не скачивать изображения")
        sub.add_argument("--allow-failures", action="store_true", help="не падать при ошибках")

    scrape_parser = subparsers.add_parser("scrape", help="скачать разделы и статьи")
    add_scrape_options(scrape_parser)

    build_parser_ = subparsers.add_parser("build", help="собрать vault из кэша")
    build_parser_.add_argument("--clean", action="store_true", help="удалить старые сгенерированные файлы")
    build_parser_.add_argument("--sections", help="slug'и разделов через запятую")

    all_parser = subparsers.add_parser("all", help="скачать и собрать")
    add_scrape_options(all_parser)
    all_parser.add_argument("--clean", action="store_true", help="очистить vault перед сборкой")

    subparsers.add_parser("verify", help="проверить целостность vault")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = build_parser().parse_args(argv)

    if args.command == "scrape":
        return scrape(
            section_slugs=args.sections,
            limit=args.limit,
            force=args.force,
            download_images=not args.no_images,
            allow_failures=args.allow_failures,
        )

    if args.command == "build":
        return build_vault(clean=args.clean, section_slugs=args.sections)

    if args.command == "all":
        code = scrape(
            section_slugs=args.sections,
            limit=args.limit,
            force=args.force,
            download_images=not args.no_images,
            allow_failures=args.allow_failures,
        )
        if code != 0 and not args.allow_failures:
            return code
        return build_vault(clean=args.clean, section_slugs=args.sections)

    if args.command == "verify":
        return verify()

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
