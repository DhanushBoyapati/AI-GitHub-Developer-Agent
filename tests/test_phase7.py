"""Tests for the security gate: approval pause, approve/reject, allowlist, validation, unknown tools, logging."""
import asyncio

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from app import security
from app.agent.graph import ask, build_graph, resume

EXECUTED = []  # records every time a tool really runs


@tool
def read_thing(owner: str, repo: str) -> str:
    """Read something."""
    EXECUTED.append("read")
    return "data"


@tool
def edit_thing(owner: str, repo: str) -> str:
    """Change something."""
    EXECUTED.append("edit")
    return "edited"


read_thing.metadata = {"readOnlyHint": True}
edit_thing.metadata = {"readOnlyHint": False}


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def call(name, **args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": "1", "type": "tool_call"}])


def setup(replies):
    EXECUTED.clear()
    logs = []
    graph = build_graph(FakeLLM(replies), [read_thing, edit_thing], allowed_repos=("me/ok",),
                        log=lambda thread, tool, args, decision, detail="": logs.append((tool, decision)))
    return graph, logs


def test_read_runs_without_approval():
    graph, logs = setup([call("read_thing", owner="any", repo="repo"), AIMessage("done")])
    turn = asyncio.run(ask(graph, "q", "t"))
    assert turn.answer == "done" and turn.pending is None
    assert EXECUTED == ["read"] and logs == [("read_thing", "auto")]


def test_write_pauses_and_does_nothing_until_approved():
    graph, logs = setup([call("edit_thing", owner="me", repo="ok"), AIMessage("done")])
    turn = asyncio.run(ask(graph, "q", "t"))
    assert turn.pending == [{"name": "edit_thing", "args": {"owner": "me", "repo": "ok"}}]
    assert EXECUTED == [] and logs == []  # nothing ran, nothing logged yet


def test_approved_write_runs():
    graph, logs = setup([call("edit_thing", owner="me", repo="ok"), AIMessage("done")])

    async def go():
        await ask(graph, "q", "t")
        return await resume(graph, True, "t")

    turn = asyncio.run(go())
    assert turn.answer == "done" and turn.tools == ("edit_thing",)
    assert EXECUTED == ["edit"] and logs == [("edit_thing", "approved")]


def test_rejected_write_never_runs():
    graph, logs = setup([call("edit_thing", owner="me", repo="ok"), AIMessage("ok, cancelled")])

    async def go():
        await ask(graph, "q", "t")
        return await resume(graph, False, "t")

    turn = asyncio.run(go())
    assert turn.answer == "ok, cancelled" and EXECUTED == []
    assert logs == [("edit_thing", "rejected")]


@pytest.mark.parametrize("call_message", [
    call("edit_thing", owner="stranger", repo="repo"),   # repo not on the allowlist
    call("edit_thing"),                                   # write without a target repo
    call("read_thing", owner="bad/name", repo="repo"),   # invalid input, even for reads
    call("delete_everything", owner="me", repo="ok"),    # tool that does not exist
])
def test_blocked_calls_skip_approval_and_never_run(call_message):
    graph, logs = setup([call_message, AIMessage("blocked")])
    turn = asyncio.run(ask(graph, "q", "t"))
    assert turn.pending is None and turn.answer == "blocked"
    assert EXECUTED == [] and logs[0][1] == "blocked"


def test_tool_without_annotation_counts_as_write():
    class NoHint:
        metadata = None

    assert security.is_write(NoHint()) is True
    assert security.is_write(read_thing) is False


def test_question_validation():
    with pytest.raises(ValueError):
        security.check_question("   ")
    with pytest.raises(ValueError):
        security.check_question("x" * 5000)
