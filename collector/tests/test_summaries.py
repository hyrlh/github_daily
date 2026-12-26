import tempfile
import unittest
from unittest.mock import patch

from collector.models import RepositorySnapshot
from collector.storage import DataStore
from collector.summaries import (
    CachedSummaryProvider,
    FallbackSummaryProvider,
    OpenAICompatibleSummaryProvider,
)


class SummaryTests(unittest.TestCase):
    def test_fallback_and_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = RepositorySnapshot(full_name="a/b", url="u", description="A project")
            store = DataStore(directory)
            provider = CachedSummaryProvider(FallbackSummaryProvider(), store)
            first = provider.summarize(repo)
            second = provider.summarize(repo)
            self.assertEqual(first["zh"], "A project")
            self.assertEqual(first, second)
            self.assertTrue(list(store.summaries_dir.glob("*.json")))

    def test_fallback_prefers_chinese_readme_for_zh_summary(self):
        repo = RepositorySnapshot(
            full_name="a/b",
            url="u",
            description="English description",
            readme="# English README",
            readme_zh="# 中文 README\n\n这是中文项目简介。",
        )
        result = FallbackSummaryProvider().summarize(repo)
        self.assertIn("中文 README", result["zh"])
        self.assertEqual(result["en"], "English description")

    def test_llm_invalid_response_falls_back(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def read(self):
                return b'{"choices": [{"message": {"content": "{}"}}]}'

        repo = RepositorySnapshot(full_name="a/b", url="u", description="A project")
        provider = OpenAICompatibleSummaryProvider("secret", fallback=FallbackSummaryProvider())
        with patch("collector.summaries.urlopen", return_value=FakeResponse()):
            result = provider.summarize(repo)
        self.assertEqual(result["generatedBy"], "fallback")
        self.assertTrue(result["llmError"])
