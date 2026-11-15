"""Integrity checks for the generated Obsidian vault."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .config import (
    MAX_PATH_LENGTH,
    VAULTS,
    VERIFY_REPORT_PATH,
    VaultConfig,
    sections_for_vault,
)
from .scraper import is_valid_image, load_manifest
from .vault import (
    Record,
    build_records,
    group_records_by_vault,
    guide_moc_path,
    link_target,
    write_text_lf,
)

FORBIDDEN_FILENAME_CHARS = set('<>:"/\\|?*#[]^')
REQUIRED_KEYS = {"title", "source", "guide", "chapter", "order"}


@dataclass
class VerifyResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def read_frontmatter(text: str) -> dict[str, str] | None:
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end == -1:
        return None
    block = text[4:end].splitlines()
    values: dict[str, str] = {}
    for line in block:
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, raw = line.split(":", 1)
        raw = raw.strip()
        if raw.startswith('"') and raw.endswith('"'):
            try:
                values[key.strip()] = json.loads(raw)
            except json.JSONDecodeError:
                values[key.strip()] = raw.strip('"')
        else:
            values[key.strip()] = raw
    return values


def code_fence_balanced(text: str) -> bool:
    fence: str | None = None
    for line in text.split("\n"):
        line = re.sub(r"^(?:>\s?)+", "", line)
        match = re.match(r"^(\s*)(`{3,})(.*)$", line)
        if fence is None and match:
            fence = match.group(2)
        elif fence is not None and match and match.group(2) == fence and not match.group(3).strip():
            fence = None
    return fence is None


def prose_text(text: str) -> str:
    """Return note text with fenced code blocks removed (callout prefixes stripped)."""
    output: list[str] = []
    fence: str | None = None
    for line in text.split("\n"):
        stripped = re.sub(r"^(?:>\s?)+", "", line)
        match = re.match(r"^(\s*)(`{3,})(.*)$", stripped)
        if fence is None and match:
            fence = match.group(2)
            continue
        if fence is not None:
            if match and match.group(2) == fence and not match.group(3).strip():
                fence = None
            continue
        output.append(stripped)
    return "\n".join(output)


def check_note(
    record: Record,
    path: Path,
    result: VerifyResult,
    note_targets: set[str],
    attachment_targets: set[str],
) -> None:
    if not path.exists():
        result.error(f"нет заметки: {record.note_rel}")
        return
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        result.error(f"BOM в файле: {record.note_rel}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        result.error(f"не UTF-8: {record.note_rel}")
        return
    if "\r\n" in text:
        result.error(f"CRLF в файле: {record.note_rel}")

    front = read_frontmatter(text)
    if front is None:
        result.error(f"нет YAML frontmatter: {record.note_rel}")
        return
    missing = REQUIRED_KEYS - set(front)
    if missing:
        result.error(f"нет свойств {sorted(missing)}: {record.note_rel}")
    if front.get("source") != record.article.url:
        result.error(
            f"source не совпадает с манифестом: {record.note_rel} "
            f"({front.get('source')} != {record.article.url})"
        )

    body = text.split("\n---", 1)[-1]
    if len(body.strip()) < 100:
        result.error(f"слишком короткая заметка: {record.note_rel}")

    if not code_fence_balanced(text):
        result.error(f"нечётные code fence: {record.note_rel}")
    prose = prose_text(text)
    prose_without_inline_code = re.sub(r"`[^`\n]*`", "", prose)
    if "\xa0" in prose_without_inline_code:
        result.error(f"NBSP в заметке: {record.note_rel}")
    for marker in ("brush:", 'class="brush'):
        if marker in prose_without_inline_code:
            result.error(f"необработанный HTML/класс {marker!r}: {record.note_rel}")
    if "&nbsp;" in prose_without_inline_code:
        result.error(f"сущность &nbsp;: {record.note_rel}")

    # Wikilinks inside fenced/inline code are literal text, not links.
    for match in re.finditer(r"(!?)\[\[([^\]]+)\]\]", prose_without_inline_code):
        is_embed = bool(match.group(1))
        target = match.group(2).split("|", 1)[0].split("#", 1)[0].strip()
        if not target or target.startswith(("http://", "https://")):
            continue
        normalized = target.replace("\\", "/")
        if normalized.startswith("./"):
            normalized = normalized[2:]
        candidates = {normalized, normalized + ".md"}
        pool = note_targets | attachment_targets
        if not (candidates & pool):
            kind = "вложение" if is_embed else "ссылка"
            result.error(f"не найдена {kind}: [[{target}]] в {record.note_rel}")


def check_filename(relative: str, vault: VaultConfig, result: VerifyResult) -> None:
    for part in Path(relative).parts:
        if any(char in FORBIDDEN_FILENAME_CHARS for char in part):
            result.error(f"запрещённый символ в пути: {relative}")
            break
        if part.endswith((" ", ".")):
            result.error(f"пробел/точка в конце сегмента: {relative}")
            break
    full = str(vault.path / relative)
    if len(full) >= MAX_PATH_LENGTH:
        result.error(f"слишком длинный путь ({len(full)}): {full}")


def check_attachments(vault: VaultConfig, result: VerifyResult) -> int:
    root = vault.path / "_attachments"
    if not root.exists():
        return 0
    count = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        count += 1
        if path.stat().st_size == 0:
            result.error(f"пустой файл изображения: {path.relative_to(vault.path)}")
            continue
        data = path.read_bytes()
        if not is_valid_image(data, path.suffix.lower()):
            result.error(f"невалидное изображение: {path.relative_to(vault.path)}")
    return count


def check_mocs(
    vault: VaultConfig,
    records_by_slug: dict[str, list[Record]],
    result: VerifyResult,
) -> None:
    for cfg in sections_for_vault(vault):
        records = records_by_slug.get(cfg.slug)
        if not records:
            continue
        moc = vault.path / guide_moc_path(cfg)
        if not moc.exists():
            result.error(f"нет содержания: {guide_moc_path(cfg)}")
            continue
        text = moc.read_text(encoding="utf-8")
        for record in records:
            if f"[[{record.link_target}|" not in text and f"[[{record.link_target}]]" not in text:
                result.error(f"в содержании нет ссылки на {record.link_target}")

    root = vault.path / vault.root_moc_name
    if not root.exists():
        result.error(f"нет корневого MOC {vault.root_moc_name}")
        return
    root_text = root.read_text(encoding="utf-8")
    for cfg in sections_for_vault(vault):
        if cfg.slug not in records_by_slug:
            continue
        target = link_target(guide_moc_path(cfg))
        if f"[[{target}|" not in root_text and f"[[{target}]]" not in root_text:
            result.error(f"в корневом MOC нет ссылки на {cfg.guide_title}")


def verify_vault(
    vault: VaultConfig,
    records_by_slug: dict[str, list[Record]],
) -> VerifyResult:
    result = VerifyResult()
    expected_articles = sum(len(records) for records in records_by_slug.values())
    result.stats["manifest_articles"] = expected_articles

    configured = {cfg.slug for cfg in sections_for_vault(vault)}
    if set(records_by_slug) == configured:
        expected = sum(cfg.expected_articles for cfg in sections_for_vault(vault))
        # 0 — число для раздела ещё не зафиксировано в config.py, сверка пропускается.
        if expected and expected_articles != expected:
            result.error(
                f"ожидалось {expected} статей в манифесте, найдено {expected_articles}"
            )

    all_notes = sorted(vault.path.rglob("*.md")) if vault.path.exists() else []
    note_targets: set[str] = set()
    for path in all_notes:
        relative = path.relative_to(vault.path).as_posix()
        note_targets.add(relative)
        if relative.endswith(".md"):
            note_targets.add(relative[:-3])

    attachment_targets: set[str] = set()
    attachments_root = vault.path / "_attachments"
    if attachments_root.exists():
        for path in attachments_root.rglob("*"):
            if path.is_file():
                attachment_targets.add(path.relative_to(vault.path).as_posix())

    for path in all_notes:
        check_filename(path.relative_to(vault.path).as_posix(), vault, result)

    for records in records_by_slug.values():
        for record in records:
            check_note(
                record,
                vault.path / record.note_rel,
                result,
                note_targets,
                attachment_targets,
            )

    result.stats["notes_found"] = len(all_notes)
    result.stats["notes_expected"] = expected_articles + len(records_by_slug) + 1
    result.stats["attachments"] = check_attachments(vault, result)
    check_mocs(vault, records_by_slug, result)

    if result.stats["notes_found"] != result.stats["notes_expected"]:
        result.error(
            f"файлов .md: {result.stats['notes_found']}, ожидалось "
            f"{result.stats['notes_expected']} (статьи + содержания + корневой MOC)"
        )
    return result


def verify() -> int:
    started = time.time()
    manifest = load_manifest()
    records_by_slug = build_records(manifest)
    grouped = group_records_by_vault(records_by_slug)
    result = VerifyResult()
    result.stats["manifest_articles"] = sum(
        len(records) for records in records_by_slug.values()
    )
    result.stats["vaults"] = {}
    totals = {"notes_found": 0, "notes_expected": 0, "attachments": 0}

    for vault in VAULTS:
        vault_records = grouped.get(vault.folder)
        if not vault_records:
            result.stats["vaults"][vault.folder] = {"skipped": True}
            continue
        vault_result = verify_vault(vault, vault_records)
        result.errors.extend(
            f"[{vault.folder}] {message}" for message in vault_result.errors
        )
        result.warnings.extend(
            f"[{vault.folder}] {message}" for message in vault_result.warnings
        )
        result.stats["vaults"][vault.folder] = vault_result.stats
        for key in totals:
            totals[key] += vault_result.stats.get(key, 0)
        print(
            f"{vault.folder}: заметок {vault_result.stats['notes_found']}/"
            f"{vault_result.stats['notes_expected']}, "
            f"вложений {vault_result.stats['attachments']}.",
            flush=True,
        )

    result.stats.update(totals)

    report = {
        "finished_at": date.today().isoformat(),
        "duration_seconds": round(time.time() - started, 1),
        "stats": result.stats,
        "errors": result.errors,
        "warnings": result.warnings,
    }
    write_text_lf(
        VERIFY_REPORT_PATH,
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
    )

    print(
        f"Проверка: заметок {result.stats['notes_found']}, "
        f"вложений {result.stats['attachments']}, "
        f"ошибок {len(result.errors)}, предупреждений {len(result.warnings)}.",
        flush=True,
    )
    for error in result.errors[:30]:
        print(f"  ! {error}", flush=True)
    if len(result.errors) > 30:
        print(f"  ... ещё {len(result.errors) - 30}", flush=True)
    for warning in result.warnings[:10]:
        print(f"  ~ {warning}", flush=True)
    return 1 if result.errors else 0
