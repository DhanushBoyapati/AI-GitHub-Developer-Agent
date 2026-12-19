"""The LangGraph agent: the "brain" that decides when to call tools.

A LangGraph is a flowchart made of nodes (functions) and edges (arrows between them):

    START -> agent --(LLM asked for tools?)--> tools -> agent -> ... -> END
              |__ no, it has the answer ________________________________-> END

- "agent" node : sends the conversation to the LLM. The LLM either answers or asks for tools.
- "tools" node : runs the requested tools. It is also the SECURITY GATE: it validates every
                 call, blocks writes outside the allowlist, pauses for human approval before
                 any write, and logs everything.
- The arrow from "tools" back to "agent" is the loop that lets the agent take several steps.
"""
from dataclasses import dataclass

from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import tools_condition
from langgraph.types import Command, interrupt

from app import audit, security
from app.agent.prompt import build_system_prompt

MAX_TOOL_CHARS = 12000  # a big diff or file must not flood the model's context


def shorten_tool_outputs(messages):
    """Cut very long tool results before sending them to the LLM (state keeps the full text)."""
    out = []
    for m in messages:
        if isinstance(m, ToolMessage) and len(m.text) > MAX_TOOL_CHARS:
            note = f"\n...[truncated {len(m.text) - MAX_TOOL_CHARS} characters]"
            m = m.model_copy(update={"content": m.text[:MAX_TOOL_CHARS] + note})
        out.append(m)
    return out


def build_graph(llm, tools, default_repo="", allowed_repos=(), log=audit.log_tool_call):
    """Assemble and compile the agent. `log` can be replaced in tests."""
    system = build_system_prompt(default_repo)
    llm_with_tools = llm.bind_tools(tools)  # tells the LLM which tools exist and how to call them
    tools_by_name = {t.name: t for t in tools}
    write_tools = {t.name for t in tools if security.is_write(t)}  # decided by readOnlyHint

    # ---- Node 1: the LLM ----
    async def agent(state: MessagesState):
        # state["messages"] is the whole conversation so far (the agent's memory).
        reply = await llm_with_tools.ainvoke([SystemMessage(system), *shorten_tool_outputs(state["messages"])])
        return {"messages": [reply]}  # returned messages are appended to the state

    # ---- Node 2: the security gate + tool runner ----
    async def run_tools(state: MessagesState, config):
        thread = config["configurable"]["thread_id"]
        calls = state["messages"][-1].tool_calls  # the tools the LLM just asked for

        # Step 1: decide what is blocked and what needs approval. No side effects yet.
        blocked, needs_approval = {}, []
        for c in calls:
            is_write = c["name"] in write_tools
            reason = None
            if c["name"] not in tools_by_name:
                reason = "unknown tool"  # the LLM invented a tool name
            else:
                # invalid owner/repo names are refused; writes must also hit an allowed repo
                reason = security.check_args(c["args"]) or (is_write and security.check_write_target(c["args"], allowed_repos))
            if reason:
                blocked[c["id"]] = reason
            elif is_write:
                needs_approval.append(c["id"])

        # Step 2: pause the whole graph until a human answers (True = approve, False = reject).
        # interrupt() saves the state; the UI shows the approval card; the graph continues
        # from here when resume() is called. Nothing has run yet, so a rejection is harmless.
        approved = True
        if needs_approval:
            approved = interrupt([{"name": c["name"], "args": c["args"]} for c in calls if c["id"] in needs_approval])

        # Step 3: run what is allowed, report what is not, and log every call.
        messages = []
        for c in calls:
            if c["id"] in blocked:
                text, decision = f"Blocked: {blocked[c['id']]}", "blocked"
            elif c["id"] in needs_approval and not approved:
                text, decision = "Rejected by the user.", "rejected"
            else:
                decision = "approved" if c["id"] in needs_approval else "auto"
                try:
                    messages.append(await tools_by_name[c["name"]].ainvoke(c))  # the real GitHub call
                    log(thread, c["name"], c["args"], decision)
                except Exception as exc:
                    messages.append(ToolMessage(f"Tool failed: {type(exc).__name__}", tool_call_id=c["id"], name=c["name"], status="error"))
                    log(thread, c["name"], c["args"], "error", type(exc).__name__)
                continue
            # Blocked or rejected: tell the LLM so it can explain it to the user.
            messages.append(ToolMessage(text, tool_call_id=c["id"], name=c["name"], status="error"))
            log(thread, c["name"], c["args"], decision, text)
        return {"messages": messages}

    # ---- Wire the nodes together ----
    graph = StateGraph(MessagesState)  # MessagesState = the agent state: a list of messages
    graph.add_node("agent", agent)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)  # to "tools" if the LLM asked for tools, else END
    graph.add_edge("tools", "agent")                        # the loop: after tools, think again
    # The checkpointer stores state per thread_id. That gives (1) conversation memory and
    # (2) the ability to pause at interrupt() and resume later.
    return graph.compile(checkpointer=InMemorySaver())


@dataclass
class Turn:
    """The result of one user turn (what the UI receives)."""
    answer: str = ""
    tools: tuple = ()      # names of tools that ran successfully this turn
    pending: list = None   # writes waiting for approval: [{"name", "args"}]; None = finished


async def _run(graph, graph_input, thread_id):
    """Run (or continue) the graph and summarize what happened."""
    # recursion_limit stops an endless agent <-> tools loop.
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}
    before = len((await graph.aget_state(config)).values.get("messages", []))
    result = await graph.ainvoke(graph_input, config)
    new = result["messages"][before:]  # only the messages created during this call
    tools = tuple(m.name for m in new if isinstance(m, ToolMessage) and m.status != "error")
    if result.get("__interrupt__"):  # the graph paused at interrupt(): approval needed
        return Turn(tools=tools, pending=result["__interrupt__"][0].value)
    return Turn(answer=result["messages"][-1].text, tools=tools)


async def ask(graph, question, thread_id):
    """Run one user turn. Same thread_id = same conversation."""
    security.check_question(question)
    return await _run(graph, {"messages": [("user", question)]}, thread_id)


async def resume(graph, approved, thread_id):
    """Continue a paused turn after the human approved (True) or rejected (False)."""
    return await _run(graph, Command(resume=approved), thread_id)
