"""Central configuration. Every setting comes from environment variables or the .env file.

Nothing else in the project reads .env directly: other modules call load_settings()
and receive a Settings object. That keeps secrets in one place.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# ROOT is the project folder (the parent of app/). Other modules use it to find logs/.
ROOT = Path(__file__).resolve().parent.parent
# Copies the variables in .env into os.environ (it never overrides ones already set).
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)  # frozen = read-only after creation, so settings cannot change by accident
class Settings:
    # --- LLM ---
    llm_provider: str      # "grok" or "ollama"
    xai_api_key: str       # secret: Grok (xAI) API key
    grok_model: str
    ollama_base_url: str
    ollama_model: str
    # --- GitHub ---
    github_token: str      # secret: GitHub access token
    github_mcp_url: str    # address of the remote GitHub MCP server
    github_test_repo: str  # default repo, "owner/name", used when the user names none
    github_allowed_repos: tuple = ()  # repos where WRITES are allowed (lower-case "owner/name")
    github_read_only: bool = False    # True = ask the server to hide all write tools

    def __repr__(self) -> str:
        # Never leak secrets through logs or accidental prints.
        return (
            f"Settings(llm_provider={self.llm_provider!r}, "
            f"github_mcp_url={self.github_mcp_url!r}, secrets=<hidden>)"
        )


def _clean(name: str, default: str = "") -> str:
    # Read one variable. Strips inline "# comments" and spaces so lines like
    # "LLM_PROVIDER=grok   # grok | ollama" parse to just "grok".
    return os.getenv(name, default).split("#", 1)[0].strip()


def _repo_name(value: str) -> str:
    """Accept 'owner/name' or a full GitHub URL; always return 'owner/name'."""
    value = value.removeprefix("https://github.com/").removesuffix("/").removesuffix(".git")
    return value


def load_settings() -> Settings:
    """Read .env / environment and build a Settings object."""
    test_repo = _repo_name(_clean("GITHUB_TEST_REPO"))
    allowed = [_repo_name(r.strip()) for r in _clean("GITHUB_ALLOWED_REPOS").split(",") if r.strip()]
    return Settings(
        llm_provider=_clean("LLM_PROVIDER", "grok").lower(),
        xai_api_key=_clean("XAI_API_KEY"),
        grok_model=_clean("GROK_MODEL"),
        ollama_base_url=_clean("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=_clean("OLLAMA_MODEL"),
        github_token=_clean("GITHUB_TOKEN"),
        github_mcp_url=_clean("GITHUB_MCP_URL", "https://api.githubcopilot.com/mcp/"),
        github_test_repo=test_repo,
        # Writes are allowed only in these repos. If GITHUB_ALLOWED_REPOS is empty we fall back
        # to the test repo; if that is empty too, the list is empty and every write is blocked.
        github_allowed_repos=tuple(r.lower() for r in (allowed or ([test_repo] if test_repo else []))),
        github_read_only=_clean("GITHUB_READ_ONLY").lower() == "true",
    )
