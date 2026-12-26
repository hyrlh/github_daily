import json
from datetime import datetime, timezone
import unittest
from urllib.parse import urlparse

from collector.github import GitHubClient, HTTPResponse
from collector.models import Snapshot, RepositorySnapshot
from collector.storage import DataStore


class StorageTests(unittest.TestCase):
    def test_round_trip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            store = DataStore(directory)
            snapshot = Snapshot(captured_at="2026-12-26T00:00:00+08:00", repositories=[RepositorySnapshot(full_name="a/b", url="u", stars=1)])
            store.save_snapshot(snapshot)
            loaded = store.load_snapshot("2026-12-26")
            self.assertEqual(loaded.repositories[0].full_name, "a/b")
            self.assertEqual(loaded.repositories[0].stars, 1)


class GitHubTests(unittest.TestCase):
    def test_client_accepts_injected_transport(self):
        seen = []
        def transport(url, headers):
            seen.append((url, headers))
            return HTTPResponse(200, {}, json.dumps({"items": [{"full_name": "a/b"}]}).encode())
        client = GitHubClient(transport=transport, retries=0)
        result = client.search_repositories("is:public")
        self.assertEqual(result[0]["full_name"], "a/b")
        self.assertIn("/search/repositories", seen[0][0])

    def test_activity_counts_recent_event_types(self):
        def transport(url, headers):
            if urlparse(url).path.endswith("/events"):
                events = [
                    {"type": "PushEvent"},
                    {"type": "IssuesEvent"},
                    {"type": "IssueCommentEvent"},
                    {"type": "PullRequestEvent"},
                    {"type": "ReleaseEvent"},
                    {"type": "WatchEvent"},
                ]
                return HTTPResponse(200, {}, json.dumps(events).encode())
            return HTTPResponse(200, {}, b"[]")

        client = GitHubClient(transport=transport, retries=0)
        self.assertEqual(
            client.get_activity("org/repo"),
            {"issues": 2.0, "prs": 1.0, "releases": 1.0, "pushes": 1.0},
        )

    def test_discover_filters_archived_and_forks_and_enriches_activity(self):
        def transport(url, headers):
            path = urlparse(url).path
            if path == "/search/repositories":
                payload = {
                    "items": [
                        {"full_name": "org/ok", "html_url": "https://github.com/org/ok", "stargazers_count": 10},
                        {"full_name": "org/fork", "fork": True, "stargazers_count": 100},
                        {"full_name": "org/archived", "archived": True, "stargazers_count": 100},
                    ]
                }
                return HTTPResponse(200, {}, json.dumps(payload).encode())
            if path == "/repos/org/ok":
                return HTTPResponse(200, {}, json.dumps({
                    "full_name": "org/ok",
                    "html_url": "https://github.com/org/ok",
                    "stargazers_count": 10,
                    "forks_count": 2,
                    "fork": False,
                    "archived": False,
                }).encode())
            if path == "/repos/org/ok/events":
                return HTTPResponse(200, {}, json.dumps([{"type": "PushEvent"}]).encode())
            return HTTPResponse(200, {}, b"{}")

        client = GitHubClient(transport=transport, retries=0)
        repositories, coverage, errors = client.discover(per_page=3, include_readme=False)
        self.assertEqual(errors, [])
        self.assertEqual([repo.full_name for repo in repositories], ["org/ok"])
        self.assertEqual(repositories[0].activity["pushes"], 1.0)
        self.assertEqual(coverage["candidateCount"], 1)

    def test_discover_adds_recent_lookback_windows_to_search_queries(self):
        seen_queries = []

        def transport(url, headers):
            parsed = urlparse(url)
            if parsed.path == "/search/repositories":
                from urllib.parse import parse_qs
                seen_queries.append(parse_qs(parsed.query).get("q", [""])[0])
                return HTTPResponse(200, {}, json.dumps({"items": []}).encode())
            return HTTPResponse(200, {}, b"{}")

        client = GitHubClient(transport=transport, retries=0)
        repositories, coverage, errors = client.discover(
            per_page=1,
            include_readme=False,
            include_activity=False,
            at=datetime(2026, 12, 26, tzinfo=timezone.utc),
        )
        self.assertEqual(repositories, [])
        self.assertEqual(errors, [])
        self.assertEqual([window["days"] for window in coverage["lookbackWindows"]], [365, 30, 7])
        self.assertTrue(any("pushed:>=2025-12-26" in query for query in seen_queries))
        self.assertTrue(any("created:>=2026-12-19" in query for query in seen_queries))

    def test_get_chinese_readme_uses_conventional_filename(self):
        def transport(url, headers):
            path = urlparse(url).path
            if path.endswith("/contents/"):
                return HTTPResponse(200, {}, json.dumps([
                    {"name": "README.zh-CN.md", "path": "README.zh-CN.md", "type": "file"},
                ]).encode())
            if path.endswith("README.zh-CN.md"):
                encoded = json.dumps({
                    "encoding": "base64",
                    "content": "5Lit5paH6Ieq5Yqo5pGY6KaB",
                }).encode()
                return HTTPResponse(200, {}, encoded)
            return HTTPResponse(404, {}, b"not found")

        client = GitHubClient(transport=transport, retries=0)
        self.assertEqual(client.get_readme_zh("org/repo"), "中文自动摘要")
