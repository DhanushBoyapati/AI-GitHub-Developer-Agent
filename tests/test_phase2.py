"""Tests for app/llm/service.py: missing settings and unknown provider give clear errors (offline)."""
import pytest

from app.config import Settings
from app.llm.service import LLMError, build_llm


def make_settings(**kw) -> Settings:
    base = dict(llm_provider="grok", xai_api_key="k", grok_model="m", ollama_base_url="http://x",
                ollama_model="o", github_token="", github_mcp_url="", github_test_repo="")
    base.update(kw)
    return Settings(**base)


def test_missing_key_raises():
    with pytest.raises(LLMError):
        build_llm(make_settings(xai_api_key=""))


def test_unknown_provider_raises():
    with pytest.raises(LLMError):
        build_llm(make_settings(llm_provider="foo"))
