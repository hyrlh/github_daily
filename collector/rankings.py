"""Period deltas and deterministic ranking logic."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

from .models import Board, Entry, Period, Report, RepositorySnapshot, Snapshot
from .periods import TIMEZONE_NAME, period_bounds
from .summaries import SummaryProvider


BOARD_WEIGHTS = {
    "trending": {"stars": 0.55, "forks": 0.25, "recency": 0.20},
    "activity": {"push": 0.45, "issues": 0.20, "prs": 0.20, "releases": 0.15},
}


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _recency_score(value: str | None, now: datetime) -> float:
    parsed = _parse_datetime(value)
    if parsed is None:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    age_days = max(0.0, (now - parsed.astimezone(timezone.utc)).total_seconds() / 86400)
    return max(0.0, min(1.0, 1.0 - age_days / 30.0))


def _normalize(value: float | int | None, maximum: float) -> float:
    if value is None:
        return 0.0
    return max(0.0, min(1.0, float(value) / max(maximum, 1.0)))


def _baseline_map(baseline: Snapshot | None) -> dict[str, RepositorySnapshot]:
    return {repo.full_name: repo for repo in baseline.repositories} if baseline else {}


def _deltas(current: RepositorySnapshot, baseline: RepositorySnapshot | None) -> tuple[int | None, int | None]:
    if baseline is None:
        return None, None
    return max(0, current.stars - baseline.stars), max(0, current.forks - baseline.forks)


def activity_score(repository: RepositorySnapshot, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    recent_push = _recency_score(repository.pushed_at or repository.updated_at, now)
    issues = repository.activity.get("issues", repository.open_issues)
    prs = repository.activity.get("prs", repository.pull_requests)
    releases = repository.activity.get("releases", repository.releases)
    weights = BOARD_WEIGHTS["activity"]
    return (
        weights["push"] * recent_push
        + weights["issues"] * _normalize(issues, 100)
        + weights["prs"] * _normalize(prs, 100)
        + weights["releases"] * _normalize(releases, 20)
    )


def _sort_key(board: Board, item: dict[str, Any], now: datetime) -> tuple[float, int, int, str]:
    star_delta = item["star_delta"]
    fork_delta = item["fork_delta"]
    repo: RepositorySnapshot = item["repo"]
    if board is Board.HEAT:
        score = float(star_delta if star_delta is not None else repo.stars)
    elif board is Board.POPULARITY:
        score = float(repo.stars)
    elif board is Board.FORKS:
        score = float(repo.forks)
    elif board is Board.TRENDING:
        score = (
            BOARD_WEIGHTS["trending"]["stars"] * _normalize(star_delta, 1000)
            + BOARD_WEIGHTS["trending"]["forks"] * _normalize(fork_delta, 300)
            + BOARD_WEIGHTS["trending"]["recency"] * _recency_score(repo.pushed_at or repo.updated_at, now)
        )
    else:
        score = activity_score(repo, now)
    return (score, repo.stars, repo.forks, repo.full_name)


def _readme_excerpt(readme: str, limit: int = 500) -> str:
    text = " ".join((readme or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def build_report(
    period: Period | str,
    board: Board | str,
    current: Snapshot,
    baseline: Snapshot | None = None,
    summary_provider: SummaryProvider | None = None,
    at: datetime | None = None,
    top_n: int = 10,
) -> Report:
    period = Period(period)
    board = Board(board)
    start, end = period_bounds(period, at or _parse_datetime(current.captured_at))
    now = _parse_datetime(current.captured_at) or datetime.now(timezone.utc)
    baseline_map = _baseline_map(baseline)
    items: list[dict[str, Any]] = []
    for repo in current.repositories:
        if repo.is_fork or repo.is_archived:
            continue
        star_delta, fork_delta = _deltas(repo, baseline_map.get(repo.full_name))
        items.append({"repo": repo, "star_delta": star_delta, "fork_delta": fork_delta})
    items.sort(key=lambda item: _sort_key(board, item, now), reverse=True)
    # full_name is used as a stable ascending tie-breaker after numeric descending values.
    items = sorted(items, key=lambda item: (-(
        _sort_key(board, item, now)[0]
    ), -item["repo"].stars, -item["repo"].forks, item["repo"].full_name))
    entries: list[Entry] = []
    for rank, item in enumerate(items[:top_n], start=1):
        repo: RepositorySnapshot = item["repo"]
        score = _sort_key(board, item, now)[0]
        summary = summary_provider.summarize(repo) if summary_provider else {
            "zh": repo.description or _readme_excerpt(repo.readme),
            "en": repo.description or _readme_excerpt(repo.readme),
            "generatedBy": "raw",
        }
        entries.append(
            Entry(
                rank=rank,
                repository=repo.full_name,
                url=repo.url,
                stars=repo.stars,
                star_delta=item["star_delta"],
                forks=repo.forks,
                fork_delta=item["fork_delta"],
                language=repo.language,
                topics=repo.topics,
                description=repo.description,
                readme_excerpt=_readme_excerpt(repo.readme),
                summary=summary,
                activity={**repo.activity, "score": activity_score(repo, now)},
                score=round(score, 6),
                captured_at=current.captured_at,
                updated_at=repo.updated_at,
                pushed_at=repo.pushed_at,
                trending_score=round(score, 6) if board is Board.TRENDING else None,
                activity_score=round(score, 6) if board is Board.ACTIVITY else None,
                highlights=summary.get("highlights", []),
                use_cases=summary.get("useCases", []),
                source=summary.get("source"),
                data_complete=item["star_delta"] is not None,
            )
        )
    coverage = dict(current.coverage)
    coverage.update({
        "candidateCount": len(current.repositories),
        "rankedCount": len(items),
        "topN": top_n,
        "historyAvailable": baseline is not None,
        "dataLimitations": "Period deltas are unavailable until a prior snapshot exists.",
    })
    ranking = {
        "primaryMetric": {
            Board.HEAT.value: "period star delta",
            Board.TRENDING.value: "normalized recent stars, forks and recency",
            Board.POPULARITY.value: "total stars",
            Board.FORKS.value: "total forks",
            Board.ACTIVITY.value: "push, issue, pull request and release activity",
        }[board.value],
        "weights": BOARD_WEIGHTS.get(board.value, {}),
        "approximate": board is Board.TRENDING,
    }
    return Report(
        period=period.value,
        board=board.value,
        start_date=start.date().isoformat(),
        end_date=(end.date() - timedelta(days=1)).isoformat(),
        generated_at=current.captured_at,
        timezone=TIMEZONE_NAME,
        coverage=coverage,
        entries=entries,
        ranking=ranking,
    )


def build_all_reports(
    current: Snapshot,
    baseline_by_period: Mapping[str, Snapshot | None] | None = None,
    summary_provider: SummaryProvider | None = None,
    at: datetime | None = None,
    top_n: int = 10,
) -> list[Report]:
    baseline_by_period = baseline_by_period or {}
    reports: list[Report] = []
    for period in Period:
        baseline = baseline_by_period.get(period.value)
        for board in Board:
            reports.append(build_report(period, board, current, baseline, summary_provider, at=at, top_n=top_n))
    return reports
