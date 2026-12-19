"""Tests for app/config.py: defaults, .env comment stripping, secret hiding, repo name and allowlist parsing."""
from app.config import load_settings


def test_settings_defaults(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert load_settings().llm_provider in {"grok", "ollama"}


def test_settings_strips_inline_comments(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama   # second option")
    assert load_settings().llm_provider == "ollama"


def test_repr_hides_secrets(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_supersecret")
    assert "ghp_supersecret" not in repr(load_settings())


def test_repo_accepts_url_or_owner_name(monkeypatch):
    for value in ["owner/repo", "https://github.com/owner/repo", "https://github.com/owner/repo.git"]:
        monkeypatch.setenv("GITHUB_TEST_REPO", value)
        assert load_settings().github_test_repo == "owner/repo"


def test_allowlist_defaults_to_test_repo_and_can_be_overridden(monkeypatch):
    monkeypatch.setenv("GITHUB_TEST_REPO", "https://github.com/Me/Test")
    monkeypatch.delenv("GITHUB_ALLOWED_REPOS", raising=False)
    assert load_settings().github_allowed_repos == ("me/test",)
    monkeypatch.setenv("GITHUB_ALLOWED_REPOS", "a/b, c/d")
    assert load_settings().github_allowed_repos == ("a/b", "c/d")
    monkeypatch.setenv("GITHUB_TEST_REPO", "")
    monkeypatch.delenv("GITHUB_ALLOWED_REPOS")
    assert load_settings().github_allowed_repos == ()  # no repo configured -> no writes at all
