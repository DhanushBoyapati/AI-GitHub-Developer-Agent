"""Runs the async agent from Streamlit's synchronous code.

Two problems are solved here:
1. The GitHub MCP connection must stay OPEN between chat messages, but Streamlit re-runs the
   script on every click. So the connection lives in one long-running task on a background
   thread (its own asyncio event loop) that survives the re-runs.
2. Many different libraries raise many different errors. friendly_error() turns them into
   short messages that are safe to show in the chat.
"""
import asyncio
import threading

from app.agent.graph import ask, build_graph, resume
from app.agent.tools import load_tools
from app.llm.service import LLMError, build_llm
from app.mcp.client import github_session

TURN_TIMEOUT = 180  # seconds to wait for the agent before giving up


def _root_cause(exc):
    """MCP/anyio wrap errors in ExceptionGroups; find the real one."""
    while getattr(exc, "exceptions", None):
        exc = exc.exceptions[0]
    return exc


def friendly_error(exc) -> str:
    """Turn any exception into a short message that is safe to show (no secrets)."""
    exc = _root_cause(exc)
    if isinstance(exc, (LLMError, ValueError)):  # messages we wrote ourselves
        return str(exc)
    # Otherwise guess the problem from the error text. Only OUR wording is returned,
    # never the original message, because that could contain request details.
    text = f"{type(exc).__name__} {exc}".lower()
    if "401" in text or "403" in text or "unauthorized" in text or "forbidden" in text or "authentication" in text:
        return "Authentication failed. Check XAI_API_KEY / GITHUB_TOKEN in .env."
    if "400" in text or "invalid api key" in text or "incorrect api key" in text:
        return "The model service rejected the request. Check your API key and model name in .env."
    if "429" in text or "rate limit" in text:
        return "Rate limit reached. Wait a moment and try again."
    if "recursion" in text:
        return "The agent took too many steps. Try a more specific question."
    if "timeout" in text or "timed out" in text:
        return "The request timed out. Try again."
    if "connect" in text or "refused" in text or "closed" in text or "name resolution" in text:
        return "Could not reach GitHub or the model service. Check your connection, then click Reconnect."
    return f"Something went wrong ({type(exc).__name__})."


class GitHubAgent:
    """What the UI talks to: .ask(question, thread_id) and .resume(approved, thread_id)."""

    def __init__(self, settings):
        self._ready = threading.Event()  # set when startup has finished (successfully or not)
        self._error = None  # set if startup fails or the connection is lost later
        # Start a background thread that runs an event loop forever.
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        asyncio.run_coroutine_threadsafe(self._main(settings), self._loop)
        # Block until connected, so a failure shows up immediately.
        if not self._ready.wait(timeout=60):
            raise RuntimeError("Could not start the agent: timed out connecting to GitHub.")
        if self._error:
            raise RuntimeError(f"Could not start the agent: {friendly_error(self._error)}")

    async def _main(self, settings):
        """The long-running task that owns the MCP connection."""
        try:
            async with github_session(settings) as session:
                tools = await load_tools(session)
                self._graph = build_graph(build_llm(settings), tools, settings.github_test_repo, settings.github_allowed_repos)
                self._ready.set()
                await asyncio.Event().wait()  # wait forever, keeping the MCP session open
        except BaseException as exc:
            self._error = exc  # startup failure, or the connection dropped later
            self._ready.set()

    def _run(self, coroutine):
        """Hand a coroutine to the background loop and wait for its result."""
        if self._error:  # the MCP connection died after startup
            coroutine.close()
            raise RuntimeError("The GitHub connection was lost. Click Reconnect in the sidebar.")
        try:
            return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(TURN_TIMEOUT)
        except Exception as exc:
            raise RuntimeError(friendly_error(exc)) from None

    def ask(self, question, thread_id):
        """Send a user message. Returns a Turn (answer, tools used, or a pending approval)."""
        return self._run(ask(self._graph, question, thread_id))

    def resume(self, approved, thread_id):
        """Answer an approval request (True = approve, False = reject)."""
        return self._run(resume(self._graph, approved, thread_id))
