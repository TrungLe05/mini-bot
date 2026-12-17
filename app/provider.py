"""Provider selection and readable API error reporting.

OpenAI wins when both provider keys are configured. Remove/comment that key
from .env to select Gemini while testing both integrations.
"""
import os


def _configured(name):
    value = os.getenv(name, "").strip()
    return bool(value and value.lower() not in {
        "replace-with-your-key", "your-key", "sk-...", "..."
    })


def active_provider():
    if _configured("OPENAI_API_KEY"):
        return "openai"
    if _configured("GEMINI_API_KEY"):
        return "gemini"
    raise RuntimeError("No AI API key configured. Set OPENAI_API_KEY or GEMINI_API_KEY in .env.")


def create_client(name=None):
    name = name or active_provider()
    try:
        if name == "openai":
            from openai import OpenAI
            return OpenAI(api_key=os.environ["OPENAI_API_KEY"])
        if name == "gemini":
            from google import genai
            return genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        raise ValueError(f"Unsupported AI provider: {name}")
    except Exception as exc:
        raise RuntimeError(f"Could not initialize {name} client: {describe_api_error(name, exc)}") from exc


def describe_api_error(name, exc):
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    detail = str(exc)
    if status in (401, 403) or "unauthorized" in detail.lower() or "api key" in detail.lower():
        advice = "API key is invalid, restricted, or lacks access; check the selected provider's key/project."
    elif status == 429 or any(term in detail.lower() for term in ("quota", "resource_exhausted", "rate limit")):
        advice = "Provider quota/rate limit reached; check usage and limits, then retry later or reduce request volume."
    elif str(status).isdigit() and int(status) >= 500:
        advice = "Provider service is temporarily unavailable; retry later."
    elif any(term in detail.lower() for term in ("timeout", "connection", "network")):
        advice = "Network/timeout error while contacting the provider; check connectivity and retry."
    else:
        advice = "Check provider configuration, store/vector-store ID, model access, and API response details."
    return f"{name} API error ({status or type(exc).__name__}): {advice} Details: {detail}"
