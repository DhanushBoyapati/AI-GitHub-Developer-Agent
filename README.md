# AI GitHub Developer Agent

A Streamlit chat app where you ask questions about GitHub repositories in plain English.
A LangGraph agent powered by Grok picks the right tools from the **official GitHub MCP server**,
runs them, and answers. Anything that changes GitHub waits for your approval.

## What it can do
| Area | Examples |
|---|---|
| Explore repos | "What files are in the repo?", "Find the Spoon-Knife repository" |
| Read & explain code | "Explain `main.py` and point out bugs", "Write a README for this project" |
| Issues | "List open issues", "Summarize issue #12", create / comment / assign (with approval) |
| Pull requests | "Review PR #3", "Summarize what changed in the latest PR" |
| Write actions | Create issues, comment, push files, open PRs (each needs your **Approve** click) |

## How it works
```
Streamlit UI ──> GitHubAgent (background thread keeps the MCP connection open)
                      │
                      ▼
              LangGraph:   START → agent ⇄ tools → END
                            │         │
                       Grok / Ollama  └─ security gate: validate → allowlist → human approval → run → log
                                              │
                                    GitHub MCP server (remote, 47 tools discovered at startup)
```
Tools are discovered dynamically; no tool name is hardcoded. Read vs write is decided from the
server's `readOnlyHint` annotation.

## Setup (Windows, PowerShell)
```powershell
python -m venv .venv                 # Python 3.12 recommended
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env               # then fill in .env
streamlit run main.py
```

### Create the GitHub token
GitHub → Settings → Developer settings → **Fine-grained personal access tokens** → Generate.
Limit it to the repositories you want to use. For read-only use, grant Contents, Issues and Pull
requests **read**. Add **write** for those only if you want the agent to make changes.

### `.env` settings
| Variable | Meaning |
|---|---|
| `LLM_PROVIDER` | `grok` (default) or `ollama` |
| `XAI_API_KEY`, `GROK_MODEL` | xAI key and model name |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | for Ollama; pick a model that supports tool calling |
| `GITHUB_TOKEN` | your fine-grained token (never commit `.env`) |
| `GITHUB_MCP_URL` | default `https://api.githubcopilot.com/mcp/` |
| `GITHUB_TEST_REPO` | default repo, `owner/name` or its URL |
| `GITHUB_ALLOWED_REPOS` | repos where writes are allowed (comma-separated); empty = the test repo only |
| `GITHUB_READ_ONLY` | `true` removes every write tool |

## Security model
1. The token lives only in `.env` (git-ignored); it is never logged or shown.
2. Read vs write comes from the MCP `readOnlyHint`; a tool without it counts as a write.
3. Writes are allowed only in `GITHUB_ALLOWED_REPOS`; a write naming no repo is blocked.
4. Before any write the graph pauses (`interrupt()`); the UI shows the exact tool and arguments.
   Nothing runs until you click **Approve**.
5. Owner/repo names and message length are validated; unknown tools are blocked.
6. Issue/PR/file text is treated as data, never as instructions (prompt-injection defence).
7. Every tool call is logged to `logs/tool_calls.jsonl` and shown in the sidebar **Tool history**.

## Project layout
```
main.py                  Streamlit entry point
app/config.py            settings from .env
app/llm/service.py       build_llm(): Grok or Ollama
app/mcp/client.py        connect to GitHub MCP, discover and call tools
app/agent/prompt.py      system prompt
app/agent/tools.py       MCP tools -> LangChain tools
app/agent/graph.py       the LangGraph agent + security gate + approval
app/agent/runner.py      keeps the MCP session alive; friendly error messages
app/security.py          validation, read/write classification, allowlist
app/audit.py             tool call log
app/ui/chat.py           chat UI, approval card, tool history, examples
scripts/                 manual checks (try_mcp.py, try_agent.py)
tests/                   pytest suites (one per phase + live tests)
```

## Tests
```powershell
python -m pytest                                   # 39 offline tests, no network
$env:RUN_LIVE="1"; python -m pytest tests/test_live.py -v   # 10 live tests (~2 min, uses API credits)
```
Live tests only read, or reject writes, so they never change GitHub.

## Troubleshooting
| Message | Fix |
|---|---|
| "Authentication failed" | Check `XAI_API_KEY` / `GITHUB_TOKEN`; the token may be expired or lack access |
| "model service rejected the request" | Check `GROK_MODEL` spelling |
| "Could not reach GitHub or the model service" | Check your connection, then click **Reconnect** |
| "The GitHub connection was lost" | Click **Reconnect** in the sidebar |
| "Blocked: owner/repo is not in GITHUB_ALLOWED_REPOS" | Add the repo to `GITHUB_ALLOWED_REPOS` |
| A write tool is missing | `GITHUB_READ_ONLY` is `true`, or your token lacks write permission |

## Known limitations
- Memory is kept in RAM: restarting the app clears conversations and any pending approval.
- Questions like "most recent PRs" can return the oldest ones; say "newest first, including closed".
- Tool results over 12,000 characters are truncated before reaching the model.
- Reconnect leaves the old connection thread idle until the app restarts.
- Ollama is supported but only lightly tested; small local models call tools less reliably.
