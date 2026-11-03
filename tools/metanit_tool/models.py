"""Data models shared by the scraper, converter and vault builder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ArticleRef:
    url: str
    file: str
    title: str
    updated: str | None = None
    images: list[str] = field(default_factory=list)
    images_failed: list[str] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "url": self.url,
            "file": self.file,
            "title": self.title,
            "images": self.images,
            "images_failed": self.images_failed,
            "status": self.status,
        }
        if self.updated:
            data["updated"] = self.updated
        if self.error:
            data["error"] = self.error
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ArticleRef":
        return cls(
            url=data["url"],
            file=data["file"],
            title=data["title"],
            updated=data.get("updated"),
            images=list(data.get("images", [])),
            images_failed=list(data.get("images_failed", [])),
            status=data.get("status", "ok"),
            error=data.get("error"),
        )


@dataclass
class Chapter:
    number: int
    title: str
    articles: list[ArticleRef] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "title": self.title,
            "articles": [article.to_dict() for article in self.articles],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Chapter":
        return cls(
            number=int(data["number"]),
            title=data["title"],
            articles=[ArticleRef.from_dict(item) for item in data.get("articles", [])],
        )


@dataclass
class Section:
    slug: str
    url: str
    title: str
    chapters: list[Chapter] = field(default_factory=list)

    @property
    def article_count(self) -> int:
        return sum(len(chapter.articles) for chapter in self.chapters)

    def to_dict(self) -> dict[str, Any]:
        return {
            "slug": self.slug,
            "url": self.url,
            "title": self.title,
            "chapters": [chapter.to_dict() for chapter in self.chapters],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Section":
        return cls(
            slug=data["slug"],
            url=data["url"],
            title=data["title"],
            chapters=[Chapter.from_dict(item) for item in data.get("chapters", [])],
        )


@dataclass
class Manifest:
    sections: list[Section] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "sections": [section.to_dict() for section in self.sections],
            "failures": self.failures,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Manifest":
        return cls(
            sections=[Section.from_dict(item) for item in data.get("sections", [])],
            failures=list(data.get("failures", [])),
            generated_at=data.get("generated_at", ""),
        )

    def section(self, slug: str) -> Section | None:
        for section in self.sections:
            if section.slug == slug:
                return section
        return None
