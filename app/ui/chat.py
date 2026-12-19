"""Streamlit chat UI: talks to the LangGraph agent; writes wait for your approval.

How Streamlit works (important for reading this file): the whole script re-runs from top to
bottom on every click or message. Anything that must survive a re-run is stored in
st.session_state (per browser tab) or cached with @st.cache_resource (per server process).

st.session_state keys used here:
  messages  - the chat shown on screen (list of {"role", "content", "tools"})
  pending   - a write waiting for Approve/Reject, or None
  thread_id - which conversation memory the agent uses
  queued    - a prompt chosen with an example button
"""
import json
import uuid

import streamlit as st

from app.agent.runner import GitHubAgent
from app.audit import read_log
from app.config import load_settings

# Prompts shown as buttons in the sidebar.
EXAMPLES = [
    "What files are in the repository?",
    "Explain the main code file and point out possible bugs.",
    "List the open issues.",
    "Show the 3 most recent pull requests, newest first, including closed ones.",
]


@st.cache_resource  # created once per server process, NOT on every re-run
def get_agent() -> GitHubAgent:
    """Start the agent (and its MCP connection) once and reuse it."""
    return GitHubAgent(load_settings())


def call_agent(method: str, *args) -> None:
    """Run agent.ask or agent.resume and store the result. Every failure becomes a chat message."""
    with st.spinner("Thinking..."):
        try:
            # getattr picks "ask" or "resume" on the agent object.
            turn = getattr(get_agent(), method)(*args, st.session_state.thread_id)
        except (RuntimeError, ValueError) as exc:
            st.session_state.messages.append({"role": "assistant", "content": f"⚠️ {exc}", "tools": []})
            return
    if turn.pending:  # the agent paused before a write: show the approval card next
        st.session_state.pending = turn.pending
    else:
        st.session_state.messages.append({"role": "assistant", "content": turn.answer, "tools": list(turn.tools)})


def reset_chat() -> None:
    """Empty the chat and give the agent a fresh memory."""
    st.session_state.messages = []
    st.session_state.pending = None
    st.session_state.thread_id = str(uuid.uuid4())  # new thread = the agent forgets


def render_sidebar(settings) -> None:
    """Status, Clear/Reconnect buttons, example prompts and the tool history."""
    with st.sidebar:
        st.header("Status")
        model = settings.grok_model if settings.llm_provider == "grok" else settings.ollama_model
        st.write(f"LLM: **{settings.llm_provider}** / `{model}`")
        st.write(f"Default repo: `{settings.github_test_repo or 'not set'}`")
        if settings.github_read_only:
            st.write("Mode: **read-only**")
        else:
            st.write("Mode: **writes need approval**")
            st.write("Writes allowed in: " + (", ".join(f"`{r}`" for r in settings.github_allowed_repos) or "*none*"))

        left, right = st.columns(2)
        if left.button("Clear chat"):
            reset_chat()
            st.rerun()
        if right.button("Reconnect"):
            get_agent.clear()  # forget the cached agent; the next message starts a fresh connection
            st.session_state.pending = None
            st.rerun()

        st.header("Try an example")
        for example in EXAMPLES:
            if st.button(example, key=example):
                st.session_state.queued = example  # picked up near the end of render()

        st.header("Tool history")  # the audit log written by app/audit.py
        log = read_log(20)
        if log:
            rows = [{"time": e["time"][11:19], "tool": e["tool"], "decision": e["decision"], "args": e["args"]} for e in log]
            st.dataframe(rows, hide_index=True)
        else:
            st.caption("No tool calls yet.")


def render_approval_card() -> None:
    """Shown while the agent is paused before a write: exact tool + arguments, Approve/Reject."""
    with st.chat_message("assistant"):
        st.warning("The agent wants to make these changes on GitHub:")
        for call in st.session_state.pending:
            st.markdown(f"**{call['name']}**")
            st.code(json.dumps(call["args"], indent=2), language="json")
        approve, reject = st.columns(2)
        # True = approved, False = rejected, None = no button clicked yet
        decision = True if approve.button("✅ Approve", type="primary") else False if reject.button("❌ Reject") else None
    if decision is not None:
        st.session_state.pending = None
        call_agent("resume", decision)  # continues the paused graph
        st.rerun()


def render() -> None:
    """Draw the whole page (called on every Streamlit re-run)."""
    settings = load_settings()
    st.set_page_config(page_title="GitHub Developer Agent", page_icon="🤖")
    st.title("GitHub Developer Agent")

    if "messages" not in st.session_state:  # first visit in this browser tab
        reset_chat()

    render_sidebar(settings)

    # Draw the conversation so far.
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("tools"):
                st.caption("Tools used: " + ", ".join(msg["tools"]))

    if st.session_state.pending:
        render_approval_card()

    # The input box is disabled while a write is waiting, so the user must decide first.
    prompt = st.chat_input("Ask about a GitHub repository...", disabled=bool(st.session_state.pending))
    prompt = prompt or st.session_state.pop("queued", None)  # example buttons feed the same path
    if prompt and not st.session_state.pending:
        st.session_state.messages.append({"role": "user", "content": prompt})
        call_agent("ask", prompt)
        st.rerun()  # redraw so the new messages appear
