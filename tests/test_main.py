import json
from pathlib import Path
from unittest.mock import patch

from app import main


def test_daily_job_writes_last_run_artifact_without_external_api(tmp_path, monkeypatch):
    articles_dir = tmp_path / "articles"
    state_dir = tmp_path / "state"
    articles_dir.mkdir()
    for index in range(30):
        (articles_dir / f"{index:03}.md").write_text("article", encoding="utf-8")

    monkeypatch.setenv("OUT_DIR", str(articles_dir))
    monkeypatch.setenv("STATE_DIR", str(state_dir))
    monkeypatch.setenv("VECTOR_STORE_ID", "test-store")

    expected_stats = {
        "added": 1,
        "updated": 0,
        "skipped": 29,
        "failed": 0,
        "files_uploaded": 1,
        "estimated_chunks": 1,
    }
    with (
        patch("app.provider.active_provider", return_value="openai"),
        patch("app.provider.create_client", return_value=object()),
        patch("app.scraper.fetch_articles", return_value=[{"id": 1}]),
        patch("app.scraper.save_articles", return_value=[]),
        patch("app.scraper.check_quality"),
        patch("app.uploader.sync", return_value=expected_stats),
    ):
        result = main.run_job()

    artifact = json.loads((state_dir / "last-run.json").read_text(encoding="utf-8"))
    assert result == artifact
    assert artifact["provider"] == "openai"
    assert artifact["store"] == "test-store"
    assert artifact["markdown_files"] == 30
    assert artifact["added"] == 1
    assert Path(articles_dir).exists()
