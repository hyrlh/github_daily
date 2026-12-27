import tempfile
import unittest
from unittest.mock import patch

from collector.models import RepositorySnapshot
from collector.storage import DataStore
from collector.summaries import (
    CachedSummaryProvider,
    FallbackSummaryProvider,
    GoogleTranslateSummaryProvider,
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

    def test_llm_failure_is_not_repeated_within_one_run(self):
        repo_a = RepositorySnapshot(full_name="a/a", url="u", description="A project")
        repo_b = RepositorySnapshot(full_name="a/b", url="u", description="Another project")
        provider = OpenAICompatibleSummaryProvider("secret", fallback=FallbackSummaryProvider())
        with patch("collector.summaries.urlopen", side_effect=OSError("temporary outage")) as request_mock:
            first = provider.summarize(repo_a)
            second = provider.summarize(repo_b)
        self.assertTrue(first["llmError"])
        self.assertTrue(second["llmError"])
        self.assertEqual(request_mock.call_count, 1)

    def test_google_translate_generates_chinese_summary(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def read(self):
                return (
                    b'{"data":{"translations":[{"translatedText":"\\u4e00\\u4e2a\\u5feb\\u901f\\u5de5\\u5177",'
                    b'"detectedSourceLanguage":"en"}]}}'
                )

        repo = RepositorySnapshot(full_name="a/b", url="u", description="A fast tool")
        provider = GoogleTranslateSummaryProvider("google-secret", fallback=FallbackSummaryProvider())
        with patch("collector.summaries.urlopen", return_value=FakeResponse()) as request_mock:
            result = provider.summarize(repo)
        self.assertEqual(result["zh"], "一个快速工具")
        self.assertEqual(result["en"], "A fast tool")
        self.assertEqual(result["generatedBy"], "google-translate")
        self.assertEqual(result["translationProvider"], "google-cloud-translation")
        self.assertEqual(result["sourceLanguage"], "en")
        request = request_mock.call_args.args[0]
        self.assertIn("key=google-secret", request.full_url)
        self.assertIn('"target": "zh-CN"', request.data.decode("utf-8"))

    def test_google_translate_keeps_repository_chinese_readme(self):
        repo = RepositorySnapshot(
            full_name="a/b",
            url="u",
            description="English description",
            readme_zh="# 中文 README\n\n这是项目简介。",
        )
        provider = GoogleTranslateSummaryProvider("google-secret", fallback=FallbackSummaryProvider())
        with patch("collector.summaries.urlopen") as request_mock:
            result = provider.summarize(repo)
        request_mock.assert_not_called()
        self.assertIn("中文 README", result["zh"])
        self.assertEqual(result["generatedBy"], "fallback")

    def test_google_translate_failure_is_not_cached(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = RepositorySnapshot(full_name="a/b", url="u", description="A project")
            store = DataStore(directory)
            provider = CachedSummaryProvider(
                GoogleTranslateSummaryProvider("google-secret", fallback=FallbackSummaryProvider()),
                store,
            )
            with patch("collector.summaries.urlopen", side_effect=OSError("temporary outage")):
                result = provider.summarize(repo)
            self.assertTrue(result["translationError"])
            self.assertEqual(list(store.summaries_dir.glob("*.json")), [])

    def test_google_provider_does_not_reuse_fallback_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = RepositorySnapshot(full_name="a/b", url="u", description="A project")
            store = DataStore(directory)
            CachedSummaryProvider(FallbackSummaryProvider(), store).summarize(repo)

            class FakeResponse:
                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc_value, traceback):
                    return False

                def read(self):
                    return b'{"data":{"translations":[{"translatedText":"\\u9879\\u76ee", "detectedSourceLanguage":"en"}]}}'

            provider = CachedSummaryProvider(
                GoogleTranslateSummaryProvider("google-secret", fallback=FallbackSummaryProvider()),
                store,
            )
            with patch("collector.summaries.urlopen", return_value=FakeResponse()):
                result = provider.summarize(repo)
            self.assertEqual(result["generatedBy"], "google-translate")
            self.assertEqual(result["zh"], "项目")
