"""The HTTP layer: who may call it, and how much they may send."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from modular_resume.api import app as api
from modular_resume.registry import discover
from modular_resume.render.typst_renderer import TypstRenderer
from modular_resume.storage.sqlite_store import SqliteStore


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(api, "MAX_UPLOAD_BYTES", 200_000)
    monkeypatch.setattr(api, "MAX_RESTORE_BYTES", 400_000)
    store = SqliteStore(tmp_path / "library.sqlite3")
    found = api.Services(store, TypstRenderer(), discover("modular_resume.importers"), {})
    with TestClient(api.create_app(found)) as opened:
        yield opened
    store.close()


@pytest.mark.parametrize("origin", ["https://example.com", "http://[", "null", ""])
def test_other_origins_are_refused(client: TestClient, origin: str) -> None:
    assert client.get("/api/status", headers={"origin": origin}).status_code == 403


def test_own_origin_is_accepted(client: TestClient) -> None:
    assert client.get("/api/status", headers={"origin": "http://testserver"}).status_code == 200


def test_declared_size_is_checked_first(client: TestClient) -> None:
    answer = client.post("/api/imports", files={"file": ("a.pdf", b"x" * 300_000)})
    assert answer.status_code == 413 and "15 MB" in answer.json()["detail"]
    # A backup may be larger, so the same size gets as far as being read.
    answer = client.post("/api/restore", files={"file": ("a.zip", b"x" * 300_000)})
    assert answer.status_code == 422 and "backup" in answer.json()["detail"]


@pytest.mark.parametrize("address", ["/api/restore", "/api/library"])
def test_undeclared_size_is_counted(client: TestClient, address: str) -> None:
    sent = 0

    def body() -> Iterator[bytes]:
        nonlocal sent
        for _ in range(60):
            sent += 10_000
            yield b"x" * 10_000

    kind = "multipart/form-data; boundary=b" if "restore" in address else "application/json"
    answer = client.post(address, content=body(), headers={"content-type": kind})
    assert answer.status_code == 413
    assert sent == 600_000


def test_sample_can_be_added_twice(client: TestClient) -> None:
    ids = {client.post("/api/sample").json()["id"] for _ in range(2)}
    assert len(ids) == 2


def test_update_everywhere_needs_the_current_version(client: TestClient) -> None:
    document = client.post("/api/sample").json()
    item = document["sections"][1]["items"][0]["children"][0]
    item |= {"mode": "edited", "override": {"kind": "bullet", "text": "Reworded"}}
    saved = client.put(f"/api/documents/{document['id']}", json=document).json()
    address = f"/api/documents/{document['id']}/items/{item['id']}/update-everywhere"
    assert client.post(address, json={"version": document["version"]}).status_code == 409
    assert client.post(address, json={"version": saved["version"]}).status_code == 200
