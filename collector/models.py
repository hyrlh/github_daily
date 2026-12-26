"""Core serializable data models for the GitHub trend dashboard."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Mapping


class Period(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class Board(StrEnum):
    HEAT = "heat"
    TRENDING = "trending"
    POPULARITY = "popularity"
    FORKS = "forks"
    ACTIVITY = "activity"


@dataclass(slots=True)
class RepositorySnapshot:
    """A point-in-time view of one public GitHub repository."""

    full_name: str
    url: str
    stars: int = 0
    forks: int = 0
    language: str | None = None
    topics: list[str] = field(default_factory=list)
    description: str = ""
    readme: str = ""
    readme_zh: str = ""
    created_at: str | None = None
    updated_at: str | None = None
    pushed_at: str | None = None
    is_fork: bool = False
    is_archived: bool = False
    open_issues: int = 0
    pull_requests: int = 0
    releases: int = 0
    watchers: int = 0
    activity: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_github(
        cls,
        payload: Mapping[str, Any],
        readme: str = "",
        readme_zh: str = "",
    ) -> "RepositorySnapshot":
        """Create a snapshot from a REST repository/search response."""
        owner = payload.get("owner") or {}
        full_name = str(payload.get("full_name") or "")
        if not full_name and owner.get("login") and payload.get("name"):
            full_name = f"{owner['login']}/{payload['name']}"
        url = str(payload.get("html_url") or payload.get("url") or "")
        topics = payload.get("topics") or []
        if isinstance(topics, str):
            topics = [topics]
        return cls(
            full_name=full_name,
            url=url,
            stars=int(payload.get("stargazers_count", payload.get("stars", 0)) or 0),
            forks=int(payload.get("forks_count", payload.get("forks", 0)) or 0),
            language=payload.get("language"),
            topics=[str(item) for item in topics],
            description=str(payload.get("description") or ""),
            readme=readme,
            readme_zh=readme_zh,
            created_at=payload.get("created_at"),
            updated_at=payload.get("updated_at"),
            pushed_at=payload.get("pushed_at"),
            is_fork=bool(payload.get("fork", payload.get("is_fork", False))),
            is_archived=bool(payload.get("archived", payload.get("is_archived", False))),
            open_issues=int(payload.get("open_issues_count", payload.get("open_issues", 0)) or 0),
            pull_requests=int(payload.get("pull_requests", 0) or 0),
            releases=int(payload.get("releases", 0) or 0),
            watchers=int(payload.get("watchers_count", payload.get("watchers", 0)) or 0),
            activity={str(k): float(v) for k, v in (payload.get("activity") or {}).items()},
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "RepositorySnapshot":
        return cls.from_github(
            payload,
            readme=str(payload.get("readme") or ""),
            readme_zh=str(payload.get("readme_zh") or payload.get("readmeZh") or ""),
        )


@dataclass(slots=True)
class Snapshot:
    captured_at: str
    repositories: list[RepositorySnapshot]
    coverage: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "capturedAt": self.captured_at,
            "repositories": [repo.to_dict() for repo in self.repositories],
            "coverage": self.coverage,
            "errors": self.errors,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "Snapshot":
        return cls(
            captured_at=str(payload.get("capturedAt") or payload.get("captured_at") or ""),
            repositories=[RepositorySnapshot.from_dict(item) for item in payload.get("repositories", [])],
            coverage=dict(payload.get("coverage") or {}),
            errors=[str(item) for item in payload.get("errors", [])],
        )


@dataclass(slots=True)
class Entry:
    rank: int
    repository: str
    url: str
    stars: int
    star_delta: int | None
    forks: int
    fork_delta: int | None
    language: str | None
    topics: list[str]
    description: str
    readme_excerpt: str
    summary: dict[str, Any]
    activity: dict[str, float]
    score: float | None
    captured_at: str
    updated_at: str | None = None
    pushed_at: str | None = None
    trending_score: float | None = None
    activity_score: float | None = None
    highlights: Any = field(default_factory=list)
    use_cases: Any = field(default_factory=list)
    source: str | None = None
    data_complete: bool = True

    def to_dict(self) -> dict[str, Any]:
        data = {
            "rank": self.rank,
            "repository": self.repository,
            "url": self.url,
            "stars": self.stars,
            "starDelta": self.star_delta,
            "forks": self.forks,
            "forkDelta": self.fork_delta,
            "language": self.language,
            "topics": self.topics,
            "description": self.description,
            "readmeExcerpt": self.readme_excerpt,
            "summary": self.summary,
            "activity": self.activity,
            "score": self.score,
            "trendingScore": self.trending_score,
            "activityScore": self.activity_score,
            "updatedAt": self.updated_at,
            "pushedAt": self.pushed_at,
            "highlights": self.highlights,
            "useCases": self.use_cases,
            "source": self.source,
            "capturedAt": self.captured_at,
            "dataComplete": self.data_complete,
        }
        return data


@dataclass(slots=True)
class Report:
    period: str
    board: str
    start_date: str
    end_date: str
    generated_at: str
    timezone: str
    coverage: dict[str, Any]
    entries: list[Entry]
    ranking: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "period": self.period,
            "board": self.board,
            "startDate": self.start_date,
            "endDate": self.end_date,
            "generatedAt": self.generated_at,
            "timezone": self.timezone,
            "coverage": self.coverage,
            "ranking": self.ranking,
            "entries": [entry.to_dict() for entry in self.entries],
        }


def iso_now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
