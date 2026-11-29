import os
from urllib.parse import urlsplit

from langchain_openai import ChatOpenAI

try:
    from llm import LLMError
except ModuleNotFoundError:
    from backend.llm import LLMError


def build_curriculum_agent_model() -> ChatOpenAI:
    api_key = os.getenv("CURRICULUM_AGENT_API_KEY", "").strip()
    if not api_key:
        raise LLMError(
            "curriculum_agent_missing_api_key",
            "Set CURRICULUM_AGENT_API_KEY in backend/.env. This credential is dedicated to curriculum-agent calls and is not shared with lesson generation.",
        )

    model_options: dict[str, str] = {
        "model": os.getenv("CURRICULUM_AGENT_MODEL", "gpt-4.1-mini").strip(),
        "api_key": api_key,
    }
    base_url = os.getenv("CURRICULUM_AGENT_BASE_URL", "").strip()
    if base_url:
        parsed_base_url = urlsplit(base_url)
        if parsed_base_url.scheme not in {"http", "https"} or not parsed_base_url.hostname:
            raise LLMError(
                "curriculum_agent_invalid_base_url",
                "CURRICULUM_AGENT_BASE_URL must be a complete http(s) URL, such as https://api.groq.com/openai/v1.",
            )
        model_options["base_url"] = base_url

    return ChatOpenAI(
        **model_options,
        temperature=0.15,
        max_tokens=16384,
        timeout=90,
        max_retries=2,
    )
