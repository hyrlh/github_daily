"""Summary generation with optional translation/LLM providers and safe fallback."""
from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .models import RepositorySnapshot
from .storage import DataStore


class SummaryProvider(Protocol):
    def summarize(self, repository: RepositorySnapshot) -> dict[str, Any]: ...


def _excerpt(text: str, limit: int = 420) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


@dataclass(slots=True)
class FallbackSummaryProvider:
    """A deterministic summary that never requires network access."""

    cache_namespace = "fallback"

    def summarize(self, repository: RepositorySnapshot) -> dict[str, Any]:
        zh_source = _excerpt(repository.readme_zh or repository.description or repository.readme)
        en_source = _excerpt(repository.description or repository.readme or repository.readme_zh)
        if not zh_source:
            zh_source = f"{repository.full_name} 是一个 GitHub 开源项目。"
        if not en_source:
            en_source = f"{repository.full_name} is an open-source GitHub repository."
        return {
            "zh": zh_source,
            "en": en_source,
            "highlights": [],
            "useCases": [],
            "generatedBy": "fallback",
            "source": "GitHub description/README",
            "translationAvailable": bool(repository.readme_zh.strip()),
            "sourceLanguage": "zh-readme" if repository.readme_zh.strip() else "source-text",
        }


@dataclass(slots=True)
class OpenAICompatibleSummaryProvider:
    """Minimal adapter for APIs exposing a Chat Completions-compatible endpoint."""

    api_key: str
    endpoint: str = "https://api.openai.com/v1/chat/completions"
    model: str = "gpt-4o-mini"
    timeout: float = 45.0
    fallback: SummaryProvider | None = None
    _failed_for_run: bool = field(default=False, init=False, repr=False)

    @property
    def cache_namespace(self) -> str:
        # Keep credentials and custom endpoint query parameters out of the
        # generated JSON cache metadata.
        return f"llm:{self.model}"

    def __post_init__(self) -> None:
        # Accept either a complete Chat Completions URL or an OpenAI-style
        # base URL such as ``https://host.example/v1``.
        normalized = self.endpoint.rstrip("/")
        if normalized.endswith("/v1"):
            normalized += "/chat/completions"
        self.endpoint = normalized

    def summarize(self, repository: RepositorySnapshot) -> dict[str, Any]:
        fallback = self.fallback or FallbackSummaryProvider()
        if not self.api_key:
            return fallback.summarize(repository)
        if self._failed_for_run:
            fallback_result = fallback.summarize(repository)
            fallback_result["llmError"] = True
            return fallback_result
        source = _excerpt(repository.description or repository.readme, 6000)
        chinese_source = _excerpt(repository.readme_zh, 6000)
        prompt = (
            "Summarize this open-source GitHub project in JSON. Return exactly keys "
            "zh, en, highlights, useCases. zh and en are concise 2-3 sentence summaries, "
            "highlights and useCases are arrays of short strings. Do not invent facts.\n\n"
            f"Repository: {repository.full_name}\nDescription/README:\n{source}\n"
            f"Chinese README (use it for the zh summary when present):\n{chinese_source}"
        )
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "You are a precise bilingual technical editor."},
                {"role": "user", "content": prompt},
            ],
        }
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
            content = body["choices"][0]["message"]["content"]
            result = json.loads(content) if isinstance(content, str) else content
            if not isinstance(result, dict) or not result.get("zh") or not result.get("en"):
                raise ValueError("LLM response missing zh/en")
            return {
                "zh": str(result["zh"]),
                "en": str(result["en"]),
                "highlights": [str(item) for item in result.get("highlights", [])],
                "useCases": [str(item) for item in result.get("useCases", [])],
                "generatedBy": "llm",
                "source": "GitHub description/README",
                "translationAvailable": True,
            }
        except Exception:
            self._failed_for_run = True
            fallback_result = fallback.summarize(repository)
            fallback_result["llmError"] = True
            return fallback_result


@dataclass(slots=True)
class GoogleTranslateSummaryProvider:
    """Translate the source description or README with Google Cloud Translation.

    This adapter uses the Google Cloud Translation Basic v2 REST endpoint. A
    Google Cloud API key is sufficient for the request, so no service-account
    JSON needs to be checked into the repository or exposed to the browser.
    The provider deliberately translates only the short source excerpt used for
    the card summary. Existing Chinese README content is kept verbatim.
    """

    api_key: str
    endpoint: str = "https://translation.googleapis.com/language/translate/v2"
    target_language: str = "zh-CN"
    timeout: float = 30.0
    fallback: SummaryProvider | None = None
    _failed_for_run: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        self.endpoint = self.endpoint.rstrip("?")

    @property
    def cache_namespace(self) -> str:
        return f"google-translate:{self.target_language}"

    def _request_url(self) -> str:
        parts = urlsplit(self.endpoint)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query["key"] = self.api_key
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))

    def summarize(self, repository: RepositorySnapshot) -> dict[str, Any]:
        fallback = self.fallback or FallbackSummaryProvider()
        fallback_result = fallback.summarize(repository)
        # A repository-maintained Chinese README is more authoritative than an
        # automatic translation and should remain unchanged.
        if repository.readme_zh.strip() or not self.api_key:
            return fallback_result
        if self._failed_for_run:
            fallback_result["translationError"] = True
            return fallback_result

        source = _excerpt(repository.description or repository.readme, 1200)
        if not source:
            return fallback_result

        payload = {
            "q": [source],
            "target": self.target_language,
            "format": "text",
        }
        request = Request(
            self._request_url(),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
            translations = ((body.get("data") or {}).get("translations") or [])
            if not translations or not translations[0].get("translatedText"):
                raise ValueError("Google Translation response missing translatedText")
            translation = translations[0]
            translated_text = html.unescape(str(translation["translatedText"])).strip()
            if not translated_text:
                raise ValueError("Google Translation response returned an empty translation")
            return {
                **fallback_result,
                "zh": translated_text,
                "generatedBy": "google-translate",
                "source": "Google Cloud Translation + GitHub description/README",
                "translationAvailable": True,
                "translationProvider": "google-cloud-translation",
                "sourceLanguage": str(translation.get("detectedSourceLanguage") or "source-text"),
            }
        except Exception:
            self._failed_for_run = True
            fallback_result["translationError"] = True
            return fallback_result


class CachedSummaryProvider:
    def __init__(self, provider: SummaryProvider, store: DataStore) -> None:
        self.provider = provider
        self.store = store

    @staticmethod
    def cache_key(repository: RepositorySnapshot) -> str:
        content = "\n".join([repository.full_name, repository.description, repository.readme, repository.readme_zh])
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:24]

    def summarize(self, repository: RepositorySnapshot) -> dict[str, Any]:
        namespace = str(getattr(self.provider, "cache_namespace", self.provider.__class__.__name__))
        key = hashlib.sha256(f"{self.cache_key(repository)}\n{namespace}".encode("utf-8")).hexdigest()[:24]
        cached = self.store.load_summary(key)
        if cached is not None:
            return cached
        result = self.provider.summarize(repository)
        result = {**result, "cacheKey": key, "cacheNamespace": namespace}
        # Transient provider failures should be retried on the next run instead
        # of being persisted as a permanent fallback result.
        if not result.get("llmError") and not result.get("translationError"):
            self.store.save_summary(key, result)
        return result
