"""LLM service: builds the chat model (Grok by default, Ollama optional).

The rest of the app never mentions Grok or Ollama. It just receives a LangChain chat model
from build_llm(), so switching provider is a one-line change in .env (LLM_PROVIDER).
"""


class LLMError(Exception):
    """A readable configuration error to show in the UI (never contains secrets)."""


def build_llm(settings):
    """Create the chat model chosen by LLM_PROVIDER in .env."""
    if settings.llm_provider == "grok":
        # Fail early with a clear message instead of a confusing error on the first question.
        if not (settings.xai_api_key and settings.grok_model):
            raise LLMError("Set XAI_API_KEY and GROK_MODEL in .env")
        # Imported here so Ollama users do not need the xAI package loaded.
        from langchain_xai import ChatXAI

        return ChatXAI(model=settings.grok_model, api_key=settings.xai_api_key)

    if settings.llm_provider == "ollama":
        if not settings.ollama_model:
            raise LLMError("Set OLLAMA_MODEL in .env")
        from langchain_ollama import ChatOllama

        return ChatOllama(model=settings.ollama_model, base_url=settings.ollama_base_url)

    raise LLMError("LLM_PROVIDER must be 'grok' or 'ollama'")
