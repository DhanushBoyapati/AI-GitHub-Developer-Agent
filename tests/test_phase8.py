"""Tests for error messages, connection failures and the Streamlit UI (offline)."""
import dataclasses

import pytest
from streamlit.testing.v1 import AppTest

from app.agent.runner import GitHubAgent, friendly_error
from app.config import ROOT, Settings
from app.llm.service import LLMError


class Boom(Exception):
    pass


@pytest.mark.parametrize("exc, expected", [
    (Exception("Error code: 401 Unauthorized"), "Authentication failed"),
    (Exception("429 rate limit"), "Rate limit"),
    (Exception("Recursion limit of 25 reached"), "too many steps"),
    (ConnectionRefusedError("refused"), "Could not reach"),
    (TimeoutError("timed out"), "timed out"),
    (LLMError("Set XAI_API_KEY in .env"), "Set XAI_API_KEY"),
    (Boom("secret-token-123"), "Something went wrong (Boom)"),
])
def test_friendly_errors(exc, expected):
    assert expected in friendly_error(exc)


def test_error_message_never_leaks_details():
    assert "secret-token-123" not in friendly_error(Boom("secret-token-123"))


def test_exception_groups_are_unwrapped():
    group = ExceptionGroup("unhandled errors in a TaskGroup", [Exception("401 Unauthorized")])
    assert "Authentication failed" in friendly_error(group)


def settings(**kw):
    base = dict(llm_provider="grok", xai_api_key="k", grok_model="m", ollama_base_url="", ollama_model="",
                github_token="t", github_mcp_url="http://127.0.0.1:1/mcp", github_test_repo="")
    base.update(kw)
    return Settings(**base)


def test_unreachable_mcp_server_gives_readable_error():
    with pytest.raises(RuntimeError, match="Could not reach"):
        GitHubAgent(settings())


def test_missing_token_gives_readable_error():
    with pytest.raises(RuntimeError, match="GITHUB_TOKEN"):
        GitHubAgent(settings(github_token=""))


def test_ui_survives_startup_failure(monkeypatch):
    """A broken connection must show a message in the chat, not crash the page."""
    monkeypatch.setenv("GITHUB_TOKEN", "")
    at = AppTest.from_file(str(ROOT / "main.py"), default_timeout=30).run()
    at.chat_input[0].set_value("hello").run()
    assert not at.exception
    assert "GITHUB_TOKEN" in at.chat_message[-1].markdown[0].value


def test_ui_example_buttons_and_history_panel_render():
    at = AppTest.from_file(str(ROOT / "main.py"), default_timeout=30).run()
    assert not at.exception
    assert len([b for b in at.sidebar.button if b.key]) == 4  # the four example buttons
    assert any(h.value == "Tool history" for h in at.sidebar.header)
