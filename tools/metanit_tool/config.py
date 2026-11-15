"""Configuration for the metanit.com -> Obsidian mirror."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
# Vaults are generated into the Obsidian library folder, not at the repo root.
VAULT_ROOT = REPO_ROOT / "obsidian"
TOOLS_DIR = REPO_ROOT / "tools"
CACHE_DIR = TOOLS_DIR / "cache"
HTML_CACHE_DIR = CACHE_DIR / "html"
IMAGE_CACHE_DIR = CACHE_DIR / "images"
MANIFEST_PATH = CACHE_DIR / "manifest.json"
REPORT_PATH = CACHE_DIR / "report.json"
BUILD_REPORT_PATH = CACHE_DIR / "build_report.json"
VERIFY_REPORT_PATH = CACHE_DIR / "verify_report.json"
GENERATED_FILES_PATH = CACHE_DIR / "generated_files.json"

BASE_URL = "https://metanit.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
ACCEPT_LANGUAGE = "ru-RU,ru;q=0.9,en;q=0.8"

TELEGRAM_BASE_URL = "https://core.telegram.org"
TELEGRAM_ACCEPT_LANGUAGE = "en-US,en;q=0.9"

# Статьи /api/*, на которые ссылаются другие страницы, но которых нет в оглавлении
# https://core.telegram.org/api. Попадают в отдельную главу в конце гайда.
# Обновляются по списку `orphans` из tools/cache/report.json после scrape.
TELEGRAM_EXTRA_CHAPTER = "Other articles not listed in the index"
TELEGRAM_EXTRA_ARTICLES: tuple[tuple[str, str], ...] = (
    ("bots/connected-business-bots", "Connected business bots"),
    ("nearby", "Nearby users and chats"),
    ("file-reference-generator", "File reference generator"),
    ("file-references/sources", "File reference sources"),
    ("file-references/db-schema", "DB schema"),
    ("file-references/map-schema", "File reference map file schema"),
    ("file-references/incoming-traversers", "Incoming file reference traversers"),
    ("file-references/outgoing-traversers", "Outgoing file reference traversers"),
    ("file-references/refresh-actions", "Refresh actions"),
)

REQUEST_TIMEOUT_MS = 30_000
RETRY_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = (2, 4, 8)
PAGE_DELAY_RANGE_SECONDS = (0.15, 0.25)

MAX_TITLE_LENGTH = 80
MAX_STEM_LENGTH = 40
MAX_PATH_LENGTH = 240


@dataclass(frozen=True)
class VaultConfig:
    folder: str
    title: str
    source_url: str
    # Источник, из которого собирается vault: "metanit" или "telegram".
    site: str = "metanit"
    # Корневой тег заметок vault'а.
    tag: str = "metanit"
    # Текст о правах на материалы для корневого MOC (две строки через \n).
    rights_note: str = (
        "Материалы принадлежат автору сайта metanit.com;\n"
        "копия предназначена для личного офлайн-чтения."
    )

    @property
    def path(self) -> Path:
        return VAULT_ROOT / self.folder

    @property
    def root_moc_name(self) -> str:
        return f"00 - {self.folder}.md"

    @property
    def source_label(self) -> str:
        parsed = urlparse(self.source_url)
        return parsed.netloc + parsed.path.rstrip("/")


CSHARP_VAULT = VaultConfig(
    folder="CSharp and .NET",
    title="Metanit — C# и .NET",
    source_url=f"{BASE_URL}/sharp/",
)
WEB_VAULT = VaultConfig(
    folder="Web Development",
    title="Metanit — Веб-разработка",
    source_url=f"{BASE_URL}/web/",
)
TELEGRAM_VAULT = VaultConfig(
    folder="Telegram API",
    title="Telegram — API",
    source_url=f"{TELEGRAM_BASE_URL}/api",
    site="telegram",
    tag="telegram",
    rights_note=(
        "Материалы принадлежат Telegram;\n"
        "копия предназначена для личного офлайн-чтения."
    ),
)
VAULTS: tuple[VaultConfig, ...] = (CSHARP_VAULT, WEB_VAULT, TELEGRAM_VAULT)
VAULTS_BY_FOLDER = {vault.folder: vault for vault in VAULTS}


@dataclass(frozen=True)
class SectionConfig:
    slug: str
    url: str
    guide_title: str
    folder: str
    tag: str
    guide_slug: str
    expected_chapters: int
    expected_articles: int
    vault: VaultConfig = CSHARP_VAULT


SECTIONS: tuple[SectionConfig, ...] = (
    SectionConfig(
        slug="tutorial",
        url=f"{BASE_URL}/sharp/tutorial/",
        guide_title="Полное руководство по C# 14 и .NET 10",
        folder="01 - Полное руководство по CSharp 14 и .NET 10",
        tag="csharp",
        guide_slug="tutorial",
        expected_chapters=27,
        expected_articles=195,
    ),
    SectionConfig(
        slug="dotnet",
        url=f"{BASE_URL}/sharp/dotnet/",
        guide_title="Дополнительное руководство по платформе .NET",
        folder="02 - Дополнительное руководство по платформе .NET",
        tag="dotnet",
        guide_slug="dotnet",
        expected_chapters=4,
        expected_articles=10,
    ),
    SectionConfig(
        slug="patterns",
        url=f"{BASE_URL}/sharp/patterns/",
        guide_title="Паттерны проектирования",
        folder="03 - Паттерны проектирования",
        tag="patterns",
        guide_slug="patterns",
        expected_chapters=7,
        expected_articles=33,
    ),
    SectionConfig(
        slug="net",
        url=f"{BASE_URL}/sharp/net/",
        guide_title="Сетевое программирование в C# и .NET",
        folder="04 - Сетевое программирование в CSharp и .NET",
        tag="networking",
        guide_slug="net",
        expected_chapters=4,
        expected_articles=35,
    ),
    SectionConfig(
        slug="algoritm",
        url=f"{BASE_URL}/sharp/algoritm/",
        guide_title="Алгоритмы и структуры данных",
        folder="05 - Алгоритмы и структуры данных",
        tag="algorithms",
        guide_slug="algoritm",
        expected_chapters=2,
        expected_articles=9,
    ),
    SectionConfig(
        slug="interview",
        url=f"{BASE_URL}/sharp/interview/",
        guide_title="Собеседование по C# и .NET",
        folder="06 - Собеседование по CSharp и .NET",
        tag="interview",
        guide_slug="interview",
        expected_chapters=1,
        expected_articles=6,
    ),
    SectionConfig(
        slug="aspnet6",
        url=f"{BASE_URL}/sharp/aspnet6/",
        guide_title="Руководство по ASP.NET Core 10",
        folder="07 - Руководство по ASP.NET Core 10",
        tag="aspnetcore",
        guide_slug="aspnetcore10",
        expected_chapters=18,
        expected_articles=90,
    ),
    SectionConfig(
        slug="aspnetmvc",
        url=f"{BASE_URL}/sharp/aspnetmvc/",
        guide_title="Руководство по ASP.NET Core MVC",
        folder="08 - Руководство по ASP.NET Core MVC",
        tag="aspnetcore-mvc",
        guide_slug="aspnetcore-mvc",
        expected_chapters=11,
        expected_articles=78,
    ),
    SectionConfig(
        slug="signalr",
        url=f"{BASE_URL}/sharp/signalr/",
        guide_title="Руководство по SignalR",
        folder="09 - Руководство по SignalR",
        tag="signalr",
        guide_slug="signalr",
        expected_chapters=1,
        expected_articles=14,
    ),
    SectionConfig(
        slug="grpc",
        url=f"{BASE_URL}/sharp/grpc/",
        guide_title="Руководство по gRPC",
        folder="10 - Руководство по gRPC",
        tag="grpc",
        guide_slug="grpc",
        expected_chapters=3,
        expected_articles=12,
    ),
    SectionConfig(
        slug="efcore",
        url=f"{BASE_URL}/sharp/efcore/",
        guide_title="Руководство по Entity Framework Core 10",
        folder="11 - Руководство по Entity Framework Core 10",
        tag="efcore",
        guide_slug="efcore",
        expected_chapters=8,
        expected_articles=58,
    ),
    SectionConfig(
        slug="javascript",
        url=f"{BASE_URL}/web/javascript/",
        guide_title="Руководство по JavaScript",
        folder="01 - Руководство по JavaScript",
        tag="javascript",
        guide_slug="javascript",
        expected_chapters=31,
        expected_articles=193,
        vault=WEB_VAULT,
    ),
    SectionConfig(
        slug="typescript",
        url=f"{BASE_URL}/web/typescript/",
        guide_title="Руководство по TypeScript",
        folder="02 - Руководство по TypeScript",
        tag="typescript",
        guide_slug="typescript",
        expected_chapters=6,
        expected_articles=38,
        vault=WEB_VAULT,
    ),
    SectionConfig(
        slug="react",
        url=f"{BASE_URL}/web/react/",
        guide_title="Руководство по React",
        folder="03 - Руководство по React",
        tag="react",
        guide_slug="react",
        expected_chapters=6,
        expected_articles=36,
        vault=WEB_VAULT,
    ),
    # 13 глав / 115 статей из оглавления https://core.telegram.org/api
    # + глава TELEGRAM_EXTRA_CHAPTER (9 статей) = 14 / 124.
    SectionConfig(
        slug="telegram",
        url=f"{TELEGRAM_BASE_URL}/api",
        guide_title="Telegram API",
        # Пустая папка: гайд лежит прямо в корне vault'а «Telegram API».
        folder="",
        tag="telegram-api",
        guide_slug="telegram-api",
        expected_chapters=14,
        expected_articles=124,
        vault=TELEGRAM_VAULT,
    ),
)

SECTIONS_BY_SLUG = {section.slug: section for section in SECTIONS}


def sections_for_vault(vault: VaultConfig) -> tuple[SectionConfig, ...]:
    return tuple(section for section in SECTIONS if section.vault == vault)

TOTAL_ARTICLES = sum(section.expected_articles for section in SECTIONS)
TOTAL_CHAPTERS = sum(section.expected_chapters for section in SECTIONS)

# SyntaxHighlighter brush names -> Markdown fence languages.
BRUSH_LANGUAGES = {
    "c#": "csharp",
    "csharp": "csharp",
    "cs": "csharp",
    "js": "javascript",
    "javascript": "javascript",
    "ts": "typescript",
    "typescript": "typescript",
    "xml": "xml",
    "html": "html",
    "xhtml": "html",
    "css": "css",
    "sql": "sql",
    "bash": "bash",
    "shell": "bash",
    "sh": "bash",
    "json": "json",
    "cshtml": "cshtml",
    "razor": "cshtml",
    "http": "http",
    "python": "python",
    "py": "python",
    "java": "java",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "text": "text",
    "plain": "text",
}

# Classes that mark preformatted console output rather than source code.
CONSOLE_CLASSES = {"consoletext", "sh"}

REMOVED_METANIT_HOSTS = ("yandex", "vk.com", "max.ru", "mc.yandex")

RESERVED_WINDOWS_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *{f"COM{i}" for i in range(1, 10)},
    *{f"LPT{i}" for i in range(1, 10)},
}
