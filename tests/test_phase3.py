"""Tests for app/mcp/client.py using a fake session: tool output and error handling (offline)."""
import asyncio
from types import SimpleNamespace

import pytest

from app.mcp.client import call_tool, github_session


class FakeSession:
    async def call_tool(self, name, args):
        ok = SimpleNamespace(text="hello")
        return SimpleNamespace(content=[ok], isError=(name == "bad"))


def test_call_tool_returns_text():
    assert asyncio.run(call_tool(FakeSession(), "good")) == "hello"


def test_call_tool_error_raises():
    with pytest.raises(RuntimeError):
        asyncio.run(call_tool(FakeSession(), "bad"))


def test_missing_token_raises():
    async def go():
        async with github_session(SimpleNamespace(github_token="")):
            pass

    with pytest.raises(ValueError):
        asyncio.run(go())
