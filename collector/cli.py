"""Command line entrypoint for collecting snapshots and generating reports."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .github import GitHubClient
from .models import Board, Period, RepositorySnapshot, Snapshot
from .rankings import build_all_reports
from .storage import DataStore
from .summaries import (
    CachedSummaryProvider,
    FallbackSummaryProvider,
    GoogleTranslateSummaryProvider,
    OpenAICompatibleSummaryProvider,
)

TIMEZONE = ZoneInfo("Asia/Shanghai")


def _now_iso() -> str:
    return datetime.now(TIMEZONE).isoformat(timespec="seconds")


def _parse_at(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _summary_provider(args: argparse.Namespace, store: DataStore):
    google_key = args.google_translate_api_key or os.getenv("GOOGLE_TRANSLATE_API_KEY")
    fallback = FallbackSummaryProvider()
    if google_key:
        google_endpoint = (
            args.google_translate_endpoint
            or os.getenv("GOOGLE_TRANSLATE_BASE_URL")
            or "https://translation.googleapis.com/language/translate/v2"
        )
        google_target = (
            args.google_translate_target
            or os.getenv("GOOGLE_TRANSLATE_TARGET")
            or "zh-CN"
        )
        fallback = GoogleTranslateSummaryProvider(
            google_key,
            endpoint=google_endpoint,
            target_language=google_target,
            fallback=fallback,
        )
    key = args.llm_api_key or os.getenv("LLM_API_KEY")
    if key:
        endpoint = args.llm_endpoint or os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1/chat/completions"
        model = args.llm_model or os.getenv("LLM_MODEL") or "gpt-4o-mini"
        provider = OpenAICompatibleSummaryProvider(key, endpoint=endpoint, model=model, fallback=fallback)
    else:
        provider = fallback
    return CachedSummaryProvider(provider, store)


def _baseline_map(store: DataStore, current: Snapshot) -> dict[str, Snapshot | None]:
    from .periods import period_bounds
    at = _parse_at(current.captured_at)
    result: dict[str, Snapshot | None] = {}
    # A gap that is too large would make a short-period delta look precise when
    # it is actually accumulated over several missed collection runs.
    tolerances = {
        Period.DAILY: timedelta(days=2),
        Period.WEEKLY: timedelta(days=8),
        Period.MONTHLY: timedelta(days=40),
        Period.YEARLY: timedelta(days=400),
    }
    for period in Period:
        start, _ = period_bounds(period, at)
        baseline = store.load_latest_before(start)
        if baseline is not None:
            captured = _parse_at(baseline.captured_at)
            if captured is None or start - captured > tolerances[period]:
                baseline = None
        result[period.value] = baseline
    return result


def _write_reports(store: DataStore, current: Snapshot, args: argparse.Namespace) -> list[Path]:
    provider = _summary_provider(args, store)
    reports = build_all_reports(
        current,
        baseline_by_period=_baseline_map(store, current),
        summary_provider=provider,
        top_n=max(1, int(args.top_n or os.getenv("TOP_N", "10"))),
    )
    paths = [store.save_report(report) for report in reports]
    report_map: dict[str, dict[str, str]] = {}
    report_list: list[dict[str, Any]] = []
    for report in reports:
        path = f"reports/{report.period}/{report.board}.json"
        report_map.setdefault(report.period, {})[report.board] = path
        report_list.append({
            "period": report.period,
            "board": report.board,
            "path": path,
            "startDate": report.start_date,
            "endDate": report.end_date,
            "entries": len(report.entries),
        })
    index = {
        "generatedAt": current.captured_at,
        "timezone": "Asia/Shanghai",
        "reports": report_map,
        "periods": report_map,
        "reportList": report_list,
    }
    store.save_index(index)
    return paths


def command_generate(args: argparse.Namespace) -> int:
    store = DataStore(args.output_dir)
    snapshots = store.load_snapshots()
    if not snapshots:
        print("No snapshots found. Run `python -m collector.cli fixture` or `collect` first.", file=sys.stderr)
        return 2
    current = max(snapshots, key=lambda item: item.captured_at)
    paths = _write_reports(store, current, args)
    print(f"Generated {len(paths)} reports from snapshot {current.captured_at}")
    return 0


def command_collect(args: argparse.Namespace) -> int:
    store = DataStore(args.output_dir)
    token = args.token or os.getenv("GITHUB_TOKEN")
    client = GitHubClient(token=token, retries=2)
    collection_at = datetime.now(TIMEZONE)
    lookback_days = tuple(
        int(item.strip())
        for item in (args.lookback_days or "365,30,7").split(",")
        if item.strip().isdigit() and int(item.strip()) > 0
    )
    try:
        repos, coverage, errors = client.discover(
            languages=[item for item in args.languages.split(",") if item] if args.languages else (),
            topics=[item for item in args.topics.split(",") if item] if args.topics else (),
            keywords=[item for item in args.keywords.split(",") if item] if args.keywords else (),
            pages=args.pages,
            per_page=args.per_page,
            include_readme=not args.skip_readme,
            at=collection_at,
            lookback_days=lookback_days,
        )
    except Exception as error:
        print(f"GitHub collection failed: {error}", file=sys.stderr)
        return 1
    snapshot = Snapshot(captured_at=collection_at.isoformat(timespec="seconds"), repositories=repos, coverage=coverage, errors=errors)
    store.save_snapshot(snapshot)
    paths = _write_reports(store, snapshot, args)
    print(f"Collected {len(repos)} repositories and generated {len(paths)} reports")
    if errors:
        print(f"Warnings: {len(errors)}", file=sys.stderr)
    return 0


def _fixture_repositories(at: datetime) -> list[RepositorySnapshot]:
    base = [
        ("acme/nebula", "AI workflow automation for teams", 98500, 12400, "Python", ["ai", "automation"], 180, 75, 12),
        ("acme/harbor", "A fast, modular web framework", 76500, 7200, "TypeScript", ["web", "framework"], 130, 48, 8),
        ("acme/atlas", "Data processing primitives for Python", 64200, 5800, "Python", ["data", "python"], 90, 34, 5),
        ("acme/orbit", "Observability toolkit for cloud-native apps", 52100, 4300, "Go", ["observability", "cloud"], 75, 29, 7),
        ("acme/spark", "A delightful Rust CLI toolkit", 43800, 3500, "Rust", ["rust", "cli"], 42, 20, 9),
        ("acme/forge", "Composable design system components", 37600, 3100, "TypeScript", ["design-system", "ui"], 60, 25, 4),
        ("acme/stream", "Event streaming utilities", 29100, 2500, "Java", ["streaming", "events"], 30, 12, 3),
        ("acme/pulse", "Lightweight metrics collector", 21400, 1900, "Go", ["metrics", "monitoring"], 22, 9, 2),
        ("acme/loom", "Collaborative notebook engine", 16700, 1300, "JavaScript", ["notebook", "collaboration"], 18, 7, 1),
        ("acme/quill", "Markdown publishing pipeline", 11200, 900, "Python", ["markdown", "publishing"], 12, 4, 2),
        ("acme/relay", "Reliable service-to-service messaging", 8600, 650, "Go", ["messaging", "distributed"], 8, 3, 1),
        ("acme/grove", "Tiny embedded database", 4900, 420, "C++", ["database", "embedded"], 4, 2, 1),
    ]
    repos: list[RepositorySnapshot] = []
    for index, (name, description, stars, forks, language, topics, issues, prs, releases) in enumerate(base):
        pushed = (at - timedelta(days=index % 18, hours=index)).isoformat()
        repos.append(
            RepositorySnapshot(
                full_name=name,
                url=f"https://github.com/{name}",
                stars=stars,
                forks=forks,
                language=language,
                topics=topics,
                description=description,
                readme=f"# {name.split('/')[-1]}\n\n{description}. Built for maintainable open-source projects.",
                created_at=(at - timedelta(days=500 + index * 30)).isoformat(),
                updated_at=pushed,
                pushed_at=pushed,
                open_issues=issues,
                pull_requests=prs,
                releases=releases,
                activity={"issues": issues, "prs": prs, "releases": releases},
            )
        )
    return repos


def command_fixture(args: argparse.Namespace) -> int:
    store = DataStore(args.output_dir)
    now = _parse_at(args.at) or datetime.now(TIMEZONE)
    repos = _fixture_repositories(now)
    # Keep a few prior snapshots so demo reports expose period deltas.
    for days, factor in ((400, 0.68), (45, 0.86), (8, 0.94)):
        captured = now - timedelta(days=days)
        historical = []
        for repo in repos:
            historical.append(RepositorySnapshot.from_dict({**repo.to_dict(), "stars": int(repo.stars * factor), "forks": int(repo.forks * factor)}))
        store.save_snapshot(Snapshot(captured_at=captured.isoformat(), repositories=historical, coverage={"source": "fixture", "historical": True}), key=captured.date().isoformat())
    current = Snapshot(captured_at=now.isoformat(), repositories=repos, coverage={"source": "fixture", "candidateCount": len(repos), "limitations": "Fixture data for local development."})
    store.save_snapshot(current, key=now.date().isoformat())
    paths = _write_reports(store, current, args)
    print(f"Wrote fixture data and {len(paths)} reports to {store.root}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GitHub daily bilingual trend dashboard data pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--output-dir", default="data")
    common.add_argument("--top-n", type=int, default=None)
    common.add_argument("--llm-api-key", default=None)
    common.add_argument("--llm-endpoint", default=None)
    common.add_argument("--llm-model", default=None)
    common.add_argument("--google-translate-api-key", default=None)
    common.add_argument("--google-translate-endpoint", default=None)
    common.add_argument("--google-translate-target", default=None)
    generate = sub.add_parser("generate", parents=[common], help="Generate reports from stored snapshots")
    generate.set_defaults(func=command_generate)
    collect = sub.add_parser("collect", parents=[common], help="Collect repositories from GitHub and generate reports")
    collect.add_argument("--token", default=None)
    collect.add_argument("--languages", default="")
    collect.add_argument("--topics", default="")
    collect.add_argument("--keywords", default="")
    collect.add_argument("--pages", type=int, default=1)
    collect.add_argument("--per-page", type=int, default=50)
    collect.add_argument("--skip-readme", action="store_true")
    collect.add_argument("--lookback-days", default="365,30,7", help="Comma-separated recent scan windows")
    collect.set_defaults(func=command_collect)
    fixture = sub.add_parser("fixture", parents=[common], help="Generate deterministic local fixture data")
    fixture.add_argument("--at", default=None, help="ISO timestamp for deterministic fixture generation")
    fixture.set_defaults(func=command_fixture)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
