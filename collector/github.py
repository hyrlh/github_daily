"""Small, dependency-free GitHub REST client with injectable transport."""
from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Iterable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from .models import RepositorySnapshot


@dataclass(slots=True)
class HTTPResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


Transport = Callable[[str, Mapping[str, str]], HTTPResponse]


class GitHubError(RuntimeError):
    pass


class GitHubClient:
    def __init__(
        self,
        token: str | None = None,
        base_url: str = "https://api.github.com",
        transport: Transport | None = None,
        retries: int = 3,
        timeout: float = 30.0,
    ) -> None:
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.transport = transport or self._urlopen_transport(timeout)
        self.retries = max(0, retries)

    @staticmethod
    def _urlopen_transport(timeout: float) -> Transport:
        def request(url: str, headers: Mapping[str, str]) -> HTTPResponse:
            req = Request(url, headers=dict(headers), method="GET")
            try:
                with urlopen(req, timeout=timeout) as response:
                    return HTTPResponse(response.status, dict(response.headers.items()), response.read())
            except HTTPError as error:
                return HTTPResponse(error.code, dict(error.headers.items()), error.read())
            except URLError as error:
                raise GitHubError(f"GitHub request failed: {error.reason}") from error

        return request

    def request_json(self, path: str, params: Mapping[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urlencode([(key, value) for key, value in params.items() if value is not None])
        headers: dict[str, str] = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "github-daily-dashboard/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            response = self.transport(url, headers)
            if 200 <= response.status < 300:
                try:
                    return json.loads(response.body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as error:
                    raise GitHubError(f"Invalid JSON from {path}") from error
            if response.status in {403, 429} or response.status >= 500:
                last_error = GitHubError(f"GitHub returned HTTP {response.status} for {path}")
                if attempt < self.retries:
                    retry_after = response.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else min(2**attempt, 8)
                    time.sleep(delay)
                    continue
            body = response.body.decode("utf-8", errors="replace")[:300]
            raise GitHubError(f"GitHub returned HTTP {response.status} for {path}: {body}")
        raise last_error or GitHubError(f"GitHub request failed for {path}")

    def search_repositories(self, query: str, page: int = 1, per_page: int = 100, sort: str = "stars") -> list[dict[str, Any]]:
        payload = self.request_json(
            "/search/repositories",
            {"q": query, "sort": sort, "order": "desc", "page": page, "per_page": min(per_page, 100)},
        )
        return list(payload.get("items") or [])

    def get_repository(self, full_name: str) -> dict[str, Any]:
        return dict(self.request_json(f"/repos/{full_name}"))

    def get_readme(self, full_name: str) -> str:
        try:
            payload = self.request_json(f"/repos/{full_name}/readme")
        except GitHubError:
            return ""
        content = payload.get("content") or ""
        if payload.get("encoding") == "base64":
            try:
                return base64.b64decode(content).decode("utf-8", errors="replace")
            except (ValueError, base64.binascii.Error):
                return ""
        return str(content)

    def get_readme_path(self, full_name: str, path: str) -> str:
        """Read a named repository file, returning an empty string when absent."""
        try:
            payload = self.request_json(f"/repos/{full_name}/contents/{quote(path, safe='')}")
        except GitHubError:
            return ""
        content = payload.get("content") or "" if isinstance(payload, dict) else ""
        if isinstance(payload, dict) and payload.get("encoding") == "base64":
            try:
                return base64.b64decode(content).decode("utf-8", errors="replace")
            except (ValueError, base64.binascii.Error):
                return ""
        return str(content)

    def get_readme_zh(self, full_name: str) -> str:
        """Find a conventional Chinese README filename with one directory request."""
        try:
            payload = self.request_json(f"/repos/{full_name}/contents/")
        except GitHubError:
            return ""
        if not isinstance(payload, list):
            return ""
        names = {
            str(item.get("name")): str(item.get("path") or item.get("name"))
            for item in payload
            if isinstance(item, dict) and item.get("type") == "file"
        }
        preferred = (
            "README.zh-CN.md",
            "README_zh.md",
            "README.zh.md",
            "README_ZH.md",
            "README_CN.md",
            "README-zh.md",
            "README.cn.md",
        )
        lower_names = {name.lower(): path for name, path in names.items()}
        for candidate in preferred:
            path = lower_names.get(candidate.lower())
            if path:
                content = self.get_readme_path(full_name, path)
                if content.strip():
                    return content
        # Also accept less common names such as README.zh-CN.markdown.
        for name, path in names.items():
            normalized = name.lower().replace("_", "-")
            if normalized.startswith("readme") and ("zh" in normalized or "cn" in normalized):
                content = self.get_readme_path(full_name, path)
                if content.strip():
                    return content
        return ""

    def get_activity(self, full_name: str, per_page: int = 100) -> dict[str, float]:
        """Count recent public repository events for the activity board.

        GitHub's repository-events endpoint exposes the latest public activity
        without requiring separate requests for issues, pull requests, releases,
        and pushes. The result is intentionally an approximation because the
        endpoint is bounded to the recent event window.
        """
        try:
            events = self.request_json(
                f"/repos/{full_name}/events",
                {"per_page": min(max(per_page, 1), 100)},
            )
        except GitHubError:
            return {}
        counts: dict[str, float] = {"issues": 0.0, "prs": 0.0, "releases": 0.0, "pushes": 0.0}
        event_map = {
            "IssuesEvent": "issues",
            "IssueCommentEvent": "issues",
            "PullRequestEvent": "prs",
            "PullRequestReviewEvent": "prs",
            "ReleaseEvent": "releases",
            "PushEvent": "pushes",
        }
        for event in events if isinstance(events, list) else []:
            key = event_map.get(str(event.get("type")))
            if key:
                counts[key] += 1.0
        return counts

    def discover(
        self,
        languages: Iterable[str] = (),
        topics: Iterable[str] = (),
        keywords: Iterable[str] = (),
        pages: int = 1,
        per_page: int = 100,
        include_readme: bool = True,
        include_activity: bool = True,
        at: datetime | None = None,
        lookback_days: Iterable[int] = (365, 30, 7),
    ) -> tuple[list[RepositorySnapshot], dict[str, Any], list[str]]:
        base = "is:public fork:false archived:false"
        queries = [base]
        query_specs: list[tuple[str, tuple[str, ...]]] = [(base, ("stars", "forks", "updated"))]
        for language in languages:
            query = f"{base} language:{language}"
            queries.append(query)
            query_specs.append((query, ("stars", "forks", "updated")))
        for topic in topics:
            query = f"{base} topic:{topic}"
            queries.append(query)
            query_specs.append((query, ("stars", "forks", "updated")))
        for keyword in keywords:
            query = f'{base} {keyword}'
            queries.append(query)
            query_specs.append((query, ("stars", "forks", "updated")))
        if len(queries) == 1:
            query = f"{base} stars:>=100"
            queries.append(query)
            query_specs.append((query, ("stars", "forks", "updated")))
        current_date = (at or datetime.now().astimezone()).date()
        lookback_windows: list[dict[str, Any]] = []
        for days in sorted({int(value) for value in lookback_days if int(value) > 0}, reverse=True):
            start_date = current_date - timedelta(days=days)
            window = {
                "days": days,
                "startDate": start_date.isoformat(),
                "filters": [f"pushed:>={start_date.isoformat()}", f"created:>={start_date.isoformat()}"],
            }
            lookback_windows.append(window)
            pushed_query = f"{base} {window['filters'][0]}"
            created_query = f"{base} {window['filters'][1]}"
            queries.extend((pushed_query, created_query))
            query_specs.extend(((pushed_query, ("updated",)), (created_query, ("stars",))))
        found: dict[str, RepositorySnapshot] = {}
        errors: list[str] = []
        sorts = ("stars", "forks", "updated")
        for query, query_sorts in query_specs:
            for sort in query_sorts:
                for page in range(1, max(1, pages) + 1):
                    try:
                        items = self.search_repositories(query, page=page, per_page=per_page, sort=sort)
                    except GitHubError as error:
                        errors.append(str(error))
                        break
                    for item in items:
                        full_name = item.get("full_name")
                        if not full_name or item.get("fork") or item.get("archived"):
                            continue
                        if full_name in found:
                            continue
                        details = item
                        try:
                            # Search results contain all fields needed by the dashboard. A details call can enrich them.
                            details = self.get_repository(full_name)
                        except GitHubError:
                            pass
                        readme = self.get_readme(full_name) if include_readme else ""
                        readme_zh = self.get_readme_zh(full_name) if include_readme else ""
                        snapshot = RepositorySnapshot.from_github(details, readme=readme, readme_zh=readme_zh)
                        if include_activity:
                            snapshot.activity = self.get_activity(full_name)
                        found[full_name] = snapshot
        coverage = {
            "source": "GitHub REST Search API",
            "queries": queries,
            "sorts": list(sorts),
            "querySorts": {query: list(query_sorts) for query, query_sorts in query_specs},
            "pages": pages,
            "perPage": per_page,
            "candidateCount": len(found),
            "lookbackWindows": lookback_windows,
            "limitations": "Candidate set is bounded by configured searches and GitHub Search result limits.",
        }
        return list(found.values()), coverage, errors
