"""Sync cleaned article Markdown files to a Gemini File Search store.

Usage:
    python uploader.py

Set GEMINI_API_KEY in .env. On the first run, a File Search store is created;
copy its resource name into GEMINI_FILE_SEARCH_STORE before the next run.
"""
import hashlib
import logging
import math
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

CHUNK_MAX_TOKENS = 800  # estimation only; Gemini File Search chooses actual chunks
CHUNK_OVERLAP_TOKENS = 200
log = logging.getLogger("uploader")


def parse_article(path):
    """Return article id, canonical URL, body hash and file path."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
    meta, body = (match.group(1), match.group(2)) if match else ("", text)
    fields = dict(line.split(": ", 1) for line in meta.splitlines() if ": " in line)
    return {
        "id": fields.get("id", path.stem).strip(),
        "url": fields.get("url", "").strip(),
        "hash": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "path": path,
        "chars": len(text),
    }


def estimate_chunks(chars):
    """Rough local estimate only; Gemini manages its own chunking."""
    tokens = chars / 4
    if tokens <= CHUNK_MAX_TOKENS:
        return 1
    stride = CHUNK_MAX_TOKENS - CHUNK_OVERLAP_TOKENS
    return 1 + math.ceil((tokens - CHUNK_MAX_TOKENS) / stride)


def _field(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _metadata_value(document, key):
    for item in _field(document, "custom_metadata", []) or []:
        if _field(item, "key") == key:
            return _field(item, "string_value") or _field(item, "stringValue")
    return None


def get_existing(client, store_name):
    """Map article id to (Gemini document resource name, content hash)."""
    existing = {}
    documents = client.file_search_stores.documents.list(parent=store_name)
    for document in documents:
        article_id = _metadata_value(document, "article_id")
        if article_id:
            existing[str(article_id)] = (
                _field(document, "name"), _metadata_value(document, "content_hash")
            )
    return existing


def classify(articles, existing):
    added, updated, skipped = [], [], []
    for article in articles:
        old = existing.get(article["id"])
        if old is None:
            added.append(article)
        elif old[1] != article["hash"]:
            updated.append((article, old[0]))
        else:
            skipped.append(article)
    return added, updated, skipped


def _store_resource_name(value):
    value = value.strip()
    if not value:
        return ""
    return value if value.startswith("fileSearchStores/") else f"fileSearchStores/{value}"


def upload_one(client, store_name, article):
    """Index one Markdown article and wait until Gemini completes ingestion."""
    config = {
        "display_name": article["path"].name,
        "mime_type": "text/markdown",
        "custom_metadata": [
            {"key": "article_id", "string_value": article["id"]},
            {"key": "content_hash", "string_value": article["hash"]},
            {"key": "article_url", "string_value": article["url"][:500]},
        ],
    }
    operation = client.file_search_stores.upload_to_file_search_store(
        file=str(article["path"]),
        file_search_store_name=store_name,
        config=config,
    )
    last_report = time.monotonic()
    while not operation.done:
        time.sleep(2)
        operation = client.operations.get(operation)
        if time.monotonic() - last_report >= 30:
            log.info("still indexing %s", article["path"].name)
            last_report = time.monotonic()
    if _field(operation, "error"):
        raise RuntimeError(f"Gemini indexing failed: {_field(operation, 'error')}")
    result = _field(operation, "response") or _field(operation, "result")
    doc_name = _field(result, "document_name") or _field(result, "documentName")
    return doc_name


def sync_gemini(client, store_name, files):
    """Sync added/changed Markdown, deleting old versions only after success."""
    articles = [parse_article(path) for path in files]
    existing = get_existing(client, store_name)
    added, updated, skipped = classify(articles, existing)
    log.info("classified: added=%d updated=%d skipped=%d",
             len(added), len(updated), len(skipped))

    failed = 0
    uploaded_ids = set()
    to_upload = added + [item for item, _ in updated]
    for index, article in enumerate(to_upload, start=1):
        try:
            upload_one(client, store_name, article)
            uploaded_ids.add(article["id"])
            log.info("indexed %s (%d/%d)", article["path"].name, index, len(to_upload))
        except Exception as exc:  # noqa: BLE001 - provider SDK errors vary by request and provider.
            failed += 1
            log.error("upload failed (%d/%d, article %s): %s",
                      index, len(to_upload), article["id"], exc)

    # Keep the previous document if indexing its replacement did not succeed.
    for article, old_name in updated:
        if article["id"] in uploaded_ids and old_name:
            try:
                client.file_search_stores.documents.delete(name=old_name)
            except Exception as exc:  # noqa: BLE001 - keep the indexed replacement if cleanup fails.
                log.warning("could not delete old document %s: %s", old_name, exc)

    stats = {
        "added": sum(a["id"] in uploaded_ids for a in added),
        "updated": sum(a["id"] in uploaded_ids for a, _ in updated),
        "skipped": len(skipped),
        "failed": failed,
        "files_uploaded": len(uploaded_ids),
        "estimated_chunks": sum(
            estimate_chunks(a["chars"])
            for a in added + [item for item, _ in updated]
            if a["id"] in uploaded_ids
        ),
    }
    log.info("SUMMARY added=%(added)d updated=%(updated)d skipped=%(skipped)d "
             "failed=%(failed)d | files_uploaded=%(files_uploaded)d "
             "estimated_chunks=%(estimated_chunks)d (estimate; Gemini controls actual chunking)", stats)
    if failed:
        raise RuntimeError(f"Gemini indexing completed with {failed} failed file(s); see per-file API errors above.")
    return stats


def _openai_existing(client, store_id):
    existing = {}
    page = client.vector_stores.files.list(vector_store_id=store_id, limit=100)
    for item in page:
        attrs = getattr(item, "attributes", None) or {}
        article_id = attrs.get("article_id")
        if article_id:
            existing[str(article_id)] = (item.id, attrs.get("content_hash"))
    return existing


def sync_openai(client, store_id, files):
    """Delta-sync articles to an OpenAI Vector Store, retaining old versions on failure."""
    articles = [parse_article(path) for path in files]
    existing = _openai_existing(client, store_id)
    added, updated, skipped = classify(articles, existing)
    todo = added + [article for article, _ in updated]
    uploaded = {}
    failed = 0
    log.info("OpenAI classified: added=%d updated=%d skipped=%d",
             len(added), len(updated), len(skipped))

    for index, article in enumerate(todo, start=1):
        try:
            with article["path"].open("rb") as stream:
                file_obj = client.files.create(file=stream, purpose="assistants")
            client.vector_stores.files.create(
                vector_store_id=store_id,
                file_id=file_obj.id,
                attributes={
                    "article_id": article["id"],
                    "content_hash": article["hash"],
                    "url": article["url"][:500],
                },
            )
            started = time.monotonic()
            while True:
                indexed = client.vector_stores.files.retrieve(
                    file_obj.id, vector_store_id=store_id
                )
                status = getattr(indexed, "status", "completed")
                if status == "completed":
                    break
                if status in ("failed", "cancelled"):
                    raise RuntimeError(
                        f"OpenAI file processing ended with status={status}: "
                        f"{getattr(indexed, 'last_error', None)}"
                    )
                if time.monotonic() - started > 1800:
                    raise TimeoutError(f"Timed out waiting for OpenAI to index {article['path'].name}")
                time.sleep(3)
            uploaded[article["id"]] = file_obj.id
            log.info("OpenAI indexed %s (%d/%d)", article["path"].name, index, len(todo))
        except Exception as exc:  # noqa: BLE001 - catch all provider SDK errors per article.
            failed += 1
            from app.provider import describe_api_error
            log.error("OpenAI upload failed (%d/%d, article %s): %s",
                      index, len(todo), article["id"], describe_api_error("OpenAI", exc))

    for article, old_file_id in updated:
        if article["id"] in uploaded:
            try:
                client.vector_stores.files.delete(old_file_id, vector_store_id=store_id)
                client.files.delete(old_file_id)
            except Exception:
                log.exception("OpenAI could not remove old file %s", old_file_id)

    stats = {
        "added": sum(a["id"] in uploaded for a in added),
        "updated": sum(a["id"] in uploaded for a, _ in updated),
        "skipped": len(skipped), "failed": failed,
        "files_uploaded": len(uploaded),
        "estimated_chunks": sum(estimate_chunks(a["chars"]) for a in todo
                                 if a["id"] in uploaded),
    }
    log.info("OpenAI SUMMARY added=%(added)d updated=%(updated)d skipped=%(skipped)d "
             "failed=%(failed)d files_uploaded=%(files_uploaded)d "
             "estimated_chunks=%(estimated_chunks)d", stats)
    if failed:
        raise RuntimeError(f"OpenAI indexing completed with {failed} failed file(s); see per-file API errors above.")
    return stats


def sync(client, store_name, files, provider_name="gemini"):
    if provider_name == "openai":
        return sync_openai(client, store_name, files)
    if provider_name == "gemini":
        return sync_gemini(client, store_name, files)
    raise ValueError(f"Unsupported AI provider: {provider_name}")


def main():
    from app.provider import active_provider, create_client, describe_api_error

    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)s %(message)s")
    provider_name = active_provider()
    articles_dir = Path(os.getenv("OUT_DIR", str(PROJECT_ROOT / "articles")))
    if not articles_dir.is_absolute():
        articles_dir = PROJECT_ROOT / articles_dir
    files = sorted(articles_dir.glob("*.md"))
    if not files:
        sys.exit(f"No .md files found in {articles_dir}/. Run scraper.py first.")
    try:
        client = create_client(provider_name)
        if provider_name == "openai":
            store_name = os.getenv("VECTOR_STORE_ID", "").strip()
            if not store_name:
                store_name = client.vector_stores.create(name="support-kb").id
                log.info("Created OpenAI Vector Store: %s", store_name)
                log.info("Save VECTOR_STORE_ID=%s in .env for future syncs.", store_name)
        else:
            store_name = _store_resource_name(os.getenv("GEMINI_FILE_SEARCH_STORE", ""))
            if not store_name:
                store_name = client.file_search_stores.create(
                    config={"display_name": "optisigns-support-kb"}
                ).name
                log.info("Created Gemini File Search store: %s", store_name)
                log.info("Save GEMINI_FILE_SEARCH_STORE=%s in .env for future syncs.", store_name)
        sync(client, store_name, files, provider_name=provider_name)
    except Exception as exc:  # noqa: BLE001 - normalize provider and SDK errors before exiting.
        log.error("%s sync failed: %s", provider_name, describe_api_error(provider_name, exc))
        sys.exit(1)


if __name__ == "__main__":
    main()
