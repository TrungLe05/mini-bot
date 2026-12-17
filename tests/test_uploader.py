"""Test logic delta cua uploader.py bang OpenAI client gia lap (khong goi mang)."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.uploader as uploader  # noqa: E402


class FakeClient:
    def __init__(self, fail_ids=()):
        self.store = {}            # file_id -> attributes
        self.deleted = []
        self.n = 0
        self.fail_ids = set(fail_ids)
        c = self
        self.files = NS(create=self._file_create, delete=lambda fid: c.deleted.append(fid))
        self.vector_stores = NS(
            files=NS(create=self._vs_file_create, list=self._vs_list,
                     retrieve=lambda file_id, vector_store_id: NS(status="completed"),
                     delete=self._vs_delete),
            retrieve=self._retrieve,
        )

    def _file_create(self, file, purpose):
        self.n += 1
        return NS(id=f"file-{self.n}")

    def _vs_file_create(self, vector_store_id, file_id, attributes, chunking_strategy=None):
        if attributes["article_id"] in self.fail_ids:
            raise RuntimeError("boom")
        self.store[file_id] = attributes

    def _vs_list(self, vector_store_id, limit=100):
        return [NS(id=k, attributes=v) for k, v in self.store.items()]

    def _vs_delete(self, file_id, vector_store_id):
        self.store.pop(file_id, None)

    def _retrieve(self, vector_store_id):
        return NS(file_counts=NS(in_progress=0, completed=len(self.store), failed=0))


def make_article(folder, aid, body, updated_at="2026-12-01"):
    p = folder / f"{aid}-x.md"
    p.write_text(f"---\nid: {aid}\ntitle: \"T\"\nurl: https://x/{aid}\nupdated_at: {updated_at}\n---\n\n{body}\n",
                 encoding="utf-8")
    return p


def test_first_run_adds_everything(tmp_path):
    files = [make_article(tmp_path, i, f"body {i}") for i in (1, 2, 3)]
    c = FakeClient()
    s = uploader.sync(c, "vs1", files, provider_name="openai")
    assert (s["added"], s["updated"], s["skipped"], s["failed"]) == (3, 0, 0, 0)
    assert len(c.store) == 3


def test_second_run_skips_unchanged(tmp_path):
    files = [make_article(tmp_path, i, f"body {i}") for i in (1, 2)]
    c = FakeClient()
    uploader.sync(c, "vs1", files, provider_name="openai")
    s = uploader.sync(c, "vs1", files, provider_name="openai")
    assert (s["added"], s["updated"], s["skipped"]) == (0, 0, 2)
    assert len(c.store) == 2


def test_changed_body_is_updated_and_old_version_removed(tmp_path):
    files = [make_article(tmp_path, i, f"body {i}") for i in (1, 2)]
    c = FakeClient()
    uploader.sync(c, "vs1", files, provider_name="openai")
    old_ids = set(c.store)
    make_article(tmp_path, 2, "body 2 CHANGED")
    s = uploader.sync(c, "vs1", files, provider_name="openai")
    assert (s["added"], s["updated"], s["skipped"]) == (0, 1, 1)
    assert len(c.store) == 2                       # khong bi trung
    assert len(old_ids - set(c.store)) == 1        # ban cu da bi xoa


def test_metadata_only_change_is_skipped(tmp_path):
    files = [make_article(tmp_path, 1, "same body", updated_at="2026-12-01")]
    c = FakeClient()
    uploader.sync(c, "vs1", files, provider_name="openai")
    make_article(tmp_path, 1, "same body", updated_at="2026-12-15")
    s = uploader.sync(c, "vs1", files, provider_name="openai")
    assert s["skipped"] == 1 and s["updated"] == 0


def test_new_article_is_added_later(tmp_path):
    files = [make_article(tmp_path, 1, "a")]
    c = FakeClient()
    uploader.sync(c, "vs1", files, provider_name="openai")
    files.append(make_article(tmp_path, 2, "b"))
    s = uploader.sync(c, "vs1", files, provider_name="openai")
    assert (s["added"], s["skipped"]) == (1, 1)


def test_one_failed_upload_does_not_stop_the_job(tmp_path):
    files = [make_article(tmp_path, i, f"body {i}") for i in (1, 2, 3)]
    c = FakeClient(fail_ids={"2"})
    with pytest.raises(RuntimeError, match="1 failed file"):
        uploader.sync(c, "vs1", files, provider_name="openai")
    assert len(c.store) == 2


def test_failed_update_keeps_old_version(tmp_path):
    files = [make_article(tmp_path, 1, "v1")]
    c = FakeClient()
    uploader.sync(c, "vs1", files, provider_name="openai")
    old_hash = next(iter(c.store.values()))["content_hash"]
    make_article(tmp_path, 1, "v2")
    c.fail_ids = {"1"}
    with pytest.raises(RuntimeError, match="1 failed file"):
        uploader.sync(c, "vs1", files, provider_name="openai")
    assert len(c.store) == 1
    assert next(iter(c.store.values()))["content_hash"] == old_hash


def test_estimate_chunks():
    assert uploader.estimate_chunks(100) == 1
    assert uploader.estimate_chunks(4 * 800) == 1
    assert uploader.estimate_chunks(4 * 1400) == 2
