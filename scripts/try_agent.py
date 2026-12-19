"""Manual check of the full agent without the web UI:  python -m scripts.try_agent "q1" "q2" ...
All questions share one conversation, so later ones can refer to earlier ones.
Any write the agent asks for is automatically REJECTED, so this script cannot change GitHub."""
import sys

from app.agent.runner import GitHubAgent
from app.config import load_settings

agent = GitHubAgent(load_settings())
for question in sys.argv[1:]:
    turn = agent.ask(question, thread_id="manual")
    if turn.pending:  # a write is waiting; this script always rejects it
        print("[write requested, rejecting]", turn.pending)
        turn = agent.resume(False, thread_id="manual")
    print(f"\nQ: {question}\n[tools: {list(turn.tools)}]\nA: {turn.answer}")
