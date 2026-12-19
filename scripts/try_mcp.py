"""Manual check of the GitHub MCP connection (no LLM involved). Run from the project folder:
  python -m scripts.try_mcp                      -> list all discovered tools
  python -m scripts.try_mcp get_me               -> call a tool
  python -m scripts.try_mcp list_issues '{"owner":"o","repo":"r"}'
"""
import asyncio
import json
import sys

from app.config import load_settings
from app.mcp.client import call_tool, github_session, list_tools


async def main(args):
    async with github_session(load_settings()) as session:
        if not args:
            tools = await list_tools(session)
            print(f"{len(tools)} tools discovered:")
            for t in tools:
                print(f"- {t.name}: {(t.description or '').splitlines()[0][:80]}")
        else:
            arguments = json.loads(args[1]) if len(args) > 1 else {}
            print((await call_tool(session, args[0], arguments))[:2000])


asyncio.run(main(sys.argv[1:]))
