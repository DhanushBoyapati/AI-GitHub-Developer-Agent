"""Tests for the LangGraph agent with a fake LLM: tool loop, memory per thread, loop limit, output truncation."""
import asyncio

import pytest
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from app.agent.graph import ask, build_graph


@tool
def get_thing(name: str) -> str:
    """Return a thing."""
    return f"thing:{name}"


get_thing.metadata = {"readOnlyHint": True}  # a read tool: runs without approval


class FakeLLM:
    """Replays prepared AI messages and records what it was sent."""

    def __init__(self, replies):
        self.replies, self.seen = list(replies), []

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        self.seen.append(messages)
        return self.replies.pop(0)


def call(i):
    return AIMessage("", tool_calls=[{"name": "get_thing", "args": {"name": str(i)}, "id": str(i), "type": "tool_call"}])


def run(llm, question="q", thread="t", graph=None):
    graph = graph or build_graph(llm, [get_thing])
    turn = asyncio.run(ask(graph, question, thread))
    return turn.answer, list(turn.tools)


def test_direct_answer():
    assert run(FakeLLM([AIMessage("hi")])) == ("hi", [])


def test_agent_loops_through_several_tools():
    llm = FakeLLM([call(1), call(2), AIMessage("final")])  # tool, tool, answer
    assert run(llm) == ("final", ["get_thing", "get_thing"])


def test_memory_within_a_thread_only():
    llm = FakeLLM([AIMessage("a1"), AIMessage("a2"), AIMessage("a3")])
    graph = build_graph(llm, [get_thing])

    async def go():
        await ask(graph, "first", "A")
        await ask(graph, "second", "A")
        await ask(graph, "other", "B")

    asyncio.run(go())
    assert len(llm.seen[1]) == 4  # system + first + a1 + second  -> remembers
    assert len(llm.seen[2]) == 2  # system + other               -> new thread forgets


def test_runaway_loop_is_stopped():
    llm = FakeLLM([call(i) for i in range(100)])
    with pytest.raises(Exception, match="recursion"):
        run(llm)


def test_long_tool_output_is_shortened_but_state_is_untouched():
    from langchain_core.messages import ToolMessage
    from app.agent.graph import MAX_TOOL_CHARS, shorten_tool_outputs

    big = ToolMessage("x" * (MAX_TOOL_CHARS + 500), tool_call_id="1")
    short = ToolMessage("small", tool_call_id="2")
    out = shorten_tool_outputs([big, short])
    assert len(out[0].text) < MAX_TOOL_CHARS + 100 and "truncated 500" in out[0].text
    assert out[1].text == "small" and len(big.text) == MAX_TOOL_CHARS + 500


def test_prompt_includes_default_repo_and_safety_rules():
    from app.agent.prompt import build_system_prompt

    assert "owner/repo" in build_system_prompt("owner/repo")
    assert "DATA" in build_system_prompt() and "approval" in build_system_prompt()
