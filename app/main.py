"""One-shot daily job: scrape the Help Center and sync changed articles."""
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_job():
    from dotenv import load_dotenv
    from app.provider import active_provider, create_client, describe_api_error

    load_dotenv(ROOT / ".env")
    os.environ.setdefault("OUT_DIR", str(ROOT / "articles"))
    import app.scraper as scraper
    import app.uploader as uploader

    state_dir = Path(os.getenv("STATE_DIR", ROOT / "state"))
    articles_dir = Path(os.getenv("OUT_DIR", ROOT / "articles"))
    provider_name = active_provider()
    if provider_name == "openai":
        store_name = os.getenv("VECTOR_STORE_ID", "").strip()
    else:
        store_name = uploader._store_resource_name(os.getenv("GEMINI_FILE_SEARCH_STORE", ""))
    if not store_name:
        raise RuntimeError(f"{provider_name} vector store ID is missing; run uploader.py once to create/index the store")

    logging.info("Scraping OptiSigns Help Center")
    articles = scraper.fetch_articles(scraper.make_session())
    saved = scraper.save_articles(articles)
    scraper.check_quality(saved)
    files = sorted(articles_dir.glob("*.md"))
    if len(files) < 30:
        raise RuntimeError(f"Expected at least 30 Markdown articles, found {len(files)}")

    client = create_client(provider_name)
    try:
        stats = uploader.sync(client, store_name, files, provider_name=provider_name)
    except Exception as exc:
        raise RuntimeError(describe_api_error(provider_name, exc)) from exc
    result = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "scraped": len(articles),
        "markdown_files": len(files),
        "store": store_name,
        "provider": provider_name,
        **stats,
    }
    state_dir.mkdir(parents=True, exist_ok=True)
    artifact = state_dir / "last-run.json"
    artifact.write_text(json.dumps(result, indent=2), encoding="utf-8")
    logging.info("Last-run artifact written to %s", artifact)
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_job()
    except Exception as exc:
        logging.exception("Daily sync failed: %s", exc)
        raise SystemExit(1) from exc
