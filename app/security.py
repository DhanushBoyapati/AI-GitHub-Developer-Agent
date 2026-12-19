"""Security checks applied to every tool call the LLM asks for.

The LLM is not trusted: text in issues or files could trick it into asking for something
harmful. These small functions are the rules the gate in app/agent/graph.py enforces.
Each check returns None when the call is fine, or a short reason string when it is not.
"""
import re

# A GitHub owner or repo name is only letters, digits, dot, dash and underscore.
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
MAX_QUESTION_CHARS = 4000  # longest message the user may send


def is_write(tool) -> bool:
    """Writes are everything not explicitly marked read-only by the MCP server (fail-closed)."""
    # The MCP server marks harmless tools with readOnlyHint=True. Missing hint -> treat as write.
    return (tool.metadata or {}).get("readOnlyHint") is not True


def check_args(args: dict) -> str | None:
    """Reject owner/repo values that are not plain GitHub names."""
    for key in ("owner", "repo"):
        if key in args and not SAFE_NAME.match(str(args[key])):
            return f"invalid {key} name"
    return None


def check_write_target(args: dict, allowed_repos) -> str | None:
    """A write must name a repo, and that repo must be on the allowlist."""
    owner, repo = args.get("owner"), args.get("repo")
    # e.g. create_repository has no owner/repo arguments: we cannot check it, so we refuse.
    if not owner or not repo:
        return "write tools must name a target repository"
    if f"{owner}/{repo}".lower() not in allowed_repos:
        return f"{owner}/{repo} is not in GITHUB_ALLOWED_REPOS"
    return None


def check_question(question: str) -> None:
    """Basic validation of what the user typed."""
    if not question.strip():
        raise ValueError("Message is empty.")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"Message is too long (max {MAX_QUESTION_CHARS} characters).")
