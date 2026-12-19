"""Turns GitHub MCP tools into LangChain tools.

An LLM can only call tools that are described in a format it understands.
The langchain-mcp-adapters package converts each MCP tool (name, description, input schema)
into a LangChain tool automatically, so we never write or hardcode a tool ourselves.
"""
from langchain_mcp_adapters.tools import load_mcp_tools


async def load_tools(session):
    """Every tool the MCP server offers becomes a LangChain tool (nothing hardcoded)."""
    return await load_mcp_tools(session)
