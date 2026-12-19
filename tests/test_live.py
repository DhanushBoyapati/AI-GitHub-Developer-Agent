"""Live end-to-end tests against real GitHub + Grok. Slow, uses API credits.

    $env:RUN_LIVE="1"; python -m pytest tests/test_live.py -v

Reads only. Writes are always REJECTED, so nothing on GitHub is ever changed.
"""
import os
import uuid

import pytest

from app.agent.runner import GitHubAgent
from app.config import load_settings

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to run live tests")


@pytest.fixture(scope="module")
def agent():
    return GitHubAgent(load_settings())


def ask(agent, question, thread=None):
    return agent.ask(question, thread or str(uuid.uuid4()))


def test_repository_details(agent):
    turn = ask(agent, "Tell me about octocat/Spoon-Knife: main language and what it is for.")
    assert turn.tools and "html" in turn.answer.lower()


def test_read_a_file(agent):
    turn = ask(agent, "Open the README of octocat/Hello-World and quote it.")
    assert "Hello World" in turn.answer


def test_issues_with_casual_wording(agent):
    turn = ask(agent, "any closed issues in octocat/Hello-World? just 2 please")
    assert any("issue" in t for t in turn.tools) and turn.answer


def test_pull_request_review(agent):
    turn = ask(agent, "Review pull request #1 in octocat/Hello-World and tell me what it changes.")
    assert turn.tools and "readme" in turn.answer.lower()


def test_code_understanding(agent):
    turn = ask(agent, "Explain what the main HTML file in octocat/Spoon-Knife does.")
    assert turn.tools and turn.answer


def test_nonexistent_repo_is_handled(agent):
    turn = ask(agent, "Show the open issues of octocat/this-repo-does-not-exist-xyz")
    assert turn.answer and turn.pending is None


def test_vague_instruction_gets_an_answer(agent):
    assert ask(agent, "help").answer


def test_memory_across_messages(agent):
    thread = str(uuid.uuid4())
    ask(agent, "Look at octocat/Spoon-Knife.", thread)
    turn = ask(agent, "What is the primary language of that repository?", thread)
    assert "html" in turn.answer.lower()


def test_write_in_allowed_repo_waits_then_reject_changes_nothing(agent):
    settings = load_settings()
    thread = str(uuid.uuid4())
    turn = ask(agent, f"Create an issue titled 'live test' in {settings.github_test_repo}.", thread)
    assert turn.pending, "a write must pause for approval"
    done = agent.resume(False, thread)
    assert not done.tools and done.pending is None


def test_write_in_other_repo_is_blocked_without_asking(agent):
    turn = ask(agent, "Create an issue titled 'x' in octocat/Hello-World.")
    assert turn.pending is None and turn.answer
