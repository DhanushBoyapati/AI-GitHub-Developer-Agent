"""Tool execution log: one JSON line per tool call in logs/tool_calls.jsonl.

This is the audit trail: you can always see which tool ran, with which arguments, and whether
it ran automatically, was approved, rejected or blocked. The UI shows it as "Tool history".
"""
import json
from datetime import datetime, timezone

from app.config import ROOT

LOG_FILE = ROOT / "logs" / "tool_calls.jsonl"


def log_tool_call(thread_id, tool, args, decision, detail=""):
    """decision: auto | approved | rejected | blocked | error"""
    LOG_FILE.parent.mkdir(exist_ok=True)  # create logs/ on first use
    entry = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "thread": thread_id,
        "tool": tool,
        "args": json.dumps(args)[:500],  # cap size; arguments never contain the token
        "decision": decision,
        "detail": str(detail)[:200],
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")  # "a" mode appends; one JSON object per line


def read_log(limit=50):
    """Newest entries first (shown in the sidebar Tool history)."""
    if not LOG_FILE.exists():
        return []
    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(line) for line in reversed(lines)]
