"""GitHub MCP client: connect to the server, discover its tools, call a tool.

MCP (Model Context Protocol) is a standard way for an AI app to use outside tools.
Here the "server" is GitHub's official MCP server and this file is the "client".
The agent itself uses the LangChain adapter (app/agent/tools.py); the helpers
list_tools() and call_tool() below are used by scripts/try_mcp.py and the tests.
"""
from contextlib import asynccontextmanager

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


@asynccontextmanager
async def github_session(settings):
    """Open an initialized MCP session to the remote GitHub MCP server.

    Use it as:  async with github_session(settings) as session: ...
    The connection closes automatically when the `with` block ends.
    """
    if not settings.github_token:
        raise ValueError("Set GITHUB_TOKEN in .env")
    # The token proves who we are. GitHub decides what we may do from the token's permissions.
    headers = {"Authorization": f"Bearer {settings.github_token}"}
    if settings.github_read_only:
        headers["X-MCP-Readonly"] = "true"  # server then hides every write tool
    # Open the HTTP stream, then wrap it in an MCP session (a conversation with the server).
    async with streamablehttp_client(settings.github_mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()  # MCP handshake
            yield session


async def list_tools(session):
    """Discover the tools the server offers (nothing is hardcoded)."""
    return (await session.list_tools()).tools


async def call_tool(session, name, arguments=None):
    """Call one tool by name and return its text output."""
    result = await session.call_tool(name, arguments or {})
    # A tool result is a list of content blocks; keep only the text ones.
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    if result.isError:
        raise RuntimeError(f"Tool '{name}' failed: {text[:300]}")
    return text
