"""Ask the OptiSigns support knowledge base through Gemini File Search.

    python ask.py "How do I add a YouTube video?"
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")
SYSTEM_PROMPT = (PROJECT_ROOT / "prompt.txt").read_text(encoding="utf-8").strip()
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


def answer_question(question, client=None):
    from app.provider import active_provider, create_client, describe_api_error

    provider_name = active_provider()
    try:
        client = client or create_client(provider_name)
        if provider_name == "openai":
            store_id = os.getenv("VECTOR_STORE_ID", "").strip()
            model = os.getenv("OPENAI_MODEL", "").strip() or DEFAULT_OPENAI_MODEL
            if not store_id:
                raise RuntimeError("OpenAI is selected (its API key is set) but VECTOR_STORE_ID is empty. Run uploader.py or remove OPENAI_API_KEY to use Gemini.")
            response = client.responses.create(
                model=model,
                instructions=SYSTEM_PROMPT,
                input=question,
                tools=[{"type": "file_search", "vector_store_ids": [store_id]}],
            )
            return {"provider": provider_name, "answer": response.output_text or "No answer returned."}

        store_name = os.getenv("GEMINI_FILE_SEARCH_STORE", "").strip()
        model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL
        if not store_name:
            raise RuntimeError("GEMINI_FILE_SEARCH_STORE is empty. Run uploader.py with Gemini selected first.")
        if not store_name.startswith("fileSearchStores/"):
            store_name = f"fileSearchStores/{store_name}"
        interaction = client.interactions.create(
            model=model,
            system_instruction=SYSTEM_PROMPT,
            input=question,
            tools=[{"type": "file_search", "file_search_store_names": [store_name]}],
            store=False,
        )
        return {"provider": provider_name,
                "answer": interaction.output_text or "Gemini returned no text."}
    except Exception as exc:
        raise RuntimeError(describe_api_error(provider_name, exc)) from exc


def main():
    result = answer_question(" ".join(sys.argv[1:]) or "How do I add a YouTube video?")
    print(result["answer"])


if __name__ == "__main__":
    main()
