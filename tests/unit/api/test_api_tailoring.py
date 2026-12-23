"""The routes that aim a document at a job, end to end over HTTP."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from modular_resume.api.app import create_app
from modular_resume.api.cli import build_services
from modular_resume.schema import DocumentInput

POSTING = """Requirements
Experience with SQL and Kubernetes.

Benefits
Dental plan and Tableau training budget.
"""


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    found = build_services(tmp_path)
    with TestClient(create_app(found)) as opened:
        yield opened
    found.store.close()  # type: ignore[attr-defined]


@pytest.fixture
def base(client: TestClient) -> dict[str, Any]:
    made: dict[str, Any] = client.post("/api/sample").json()
    return made


def draft(document: dict[str, Any]) -> dict[str, Any]:
    """The part of a stored document the draft routes accept."""
    return {k: v for k, v in document.items() if k in DocumentInput.model_fields}


def start(client: TestClient, base_id: str | None = None, **fields: object) -> dict[str, Any]:
    body = {"application": {"company": "Moss Agency", **fields}, "base_document_id": base_id}
    answer = client.post("/api/applications", json=body)
    assert answer.status_code == 201, answer.text
    started: dict[str, Any] = answer.json()
    return started


def test_starting_an_application_copies_and_links(client: TestClient, base: dict[str, Any]) -> None:
    direction = client.post("/api/directions", json={"name": "Data"}).json()
    started = start(client, base["id"], role="Analyst", direction_id=direction["id"])
    copy = client.get(f"/api/documents/{started['document_id']}").json()
    assert copy["title"] == "Moss Agency, Analyst"
    assert copy["application_id"] == started["application"]["id"]
    assert copy["direction_id"] == direction["id"]
    assert client.get(f"/api/documents/{base['id']}").json() == base


def test_existing_application_can_get_a_document_later(
    client: TestClient, base: dict[str, Any]
) -> None:
    application = start(client)["application"]
    made = client.post(
        f"/api/applications/{application['id']}/documents", json={"base_document_id": base["id"]}
    ).json()
    assert (made["title"], made["application_id"]) == ("Moss Agency", application["id"])
    listed = {d["id"]: d["application_id"] for d in client.get("/api/documents").json()}
    assert listed == {made["id"]: application["id"], base["id"]: None}


def test_starting_with_something_missing_creates_nothing(
    client: TestClient, base: dict[str, Any]
) -> None:
    wrong = [
        {"application": {"company": "Moss"}, "base_document_id": "gone"},
        {
            "application": {"company": "Moss", "direction_id": "gone"},
            "base_document_id": base["id"],
        },
    ]
    assert [client.post("/api/applications", json=b).status_code for b in wrong] == [404, 404]
    assert client.get("/api/applications").json() == []


def test_terms_follow_the_unsaved_document(client: TestClient, base: dict[str, Any]) -> None:
    started = start(client, base["id"], posting=POSTING)
    address = f"/api/applications/{started['application']['id']}/terms"

    def places(document: dict[str, Any]) -> dict[str, int]:
        answer = client.post(address, json=document)
        assert answer.status_code == 200, answer.text
        return {t["term"].lower(): len(t["places"]) for t in answer.json()["terms"]}

    before = places(draft(base) | {"sections": []})
    assert before["kubernetes"] == 0 and "tableau" not in before
    bullet = base["sections"][1]["items"][0]["children"][0]
    bullet |= {"mode": "edited", "override": {"kind": "bullet", "text": "Ran Kubernetes"}}
    assert places(draft(base))["kubernetes"] == 1


def test_comparing_a_version_with_the_document(client: TestClient, base: dict[str, Any]) -> None:
    address = f"/api/documents/{base['id']}"
    version = client.post(f"{address}/versions", json={"name": "First"}).json()
    same = {"left": {"kind": "version", "id": version["id"]}}
    same["right"] = {"kind": "document", "id": base["id"]}
    found = client.post("/api/compare", json=same).json()
    assert found["left_title"] == "First" and {r["status"] for r in found["rows"]} == {"same"}
    saved = client.put(address, json={**base, "sections": base["sections"][1:]}).json()
    found = client.post("/api/compare", json=same).json()
    assert "left_only" in {r["status"] for r in found["rows"]}
    back = client.post(f"/api/versions/{version['id']}/restore", json={"version": 1})
    assert back.status_code == 409
    back = client.post(f"/api/versions/{version['id']}/restore", json={"version": saved["version"]})
    assert len(back.json()["sections"]) == len(base["sections"])
    assert len(client.get(f"{address}/versions").json()) == 2


def test_export_can_be_compared_and_scored(client: TestClient, base: dict[str, Any]) -> None:
    made = client.post(f"/api/documents/{base['id']}/export", json={"format": "pdf"})
    assert made.status_code == 201, made.text
    snapshot = client.get(f"/api/documents/{base['id']}/snapshots").json()[0]
    sides = [{"kind": "export", "id": snapshot["id"]}, {"kind": "document", "id": base["id"]}]
    answer = client.post("/api/compare", json={"left": sides[0], "right": sides[1]})
    assert {r["status"] for r in answer.json()["rows"]} == {"same"}
    address = f"/api/snapshots/{snapshot['id']}/score"
    assert (
        client.put(address, json={"score": {"score": 84}}).json()["external_score"]["score"] == 84
    )
    assert client.put(address, json={"score": None}).json()["external_score"] is None


def test_jargon_list_reaches_the_checks(client: TestClient, base: dict[str, Any]) -> None:
    client.put("/api/jargon", json=[{"word": base["sections"][1]["title"]}, {"word": "the"}])
    report = client.post(
        "/api/drafts/checks", json={"document": draft(base), "document_id": base["id"]}
    ).json()
    assert "jargon" in {f["rule_id"] for f in report["findings"]}


def test_marked_export_comes_back_as_proposed_changes(
    client: TestClient, base: dict[str, Any]
) -> None:
    export = {"document": draft(base), "document_id": base["id"], "markers": True}
    text = client.post("/api/drafts/markdown", json=export).json()["text"]
    address = f"/api/documents/{base['id']}/markdown-review"
    review = client.post(address, json={"text": text, "document": draft(base)}).json()
    assert review["changes"] == [] and review["unplaced"] == [] and review["matched_by_marker"]
    line = next(x for x in text.splitlines() if x.startswith("- "))
    changed = text.replace(line, line.replace("- ", "- Carefully ", 1))
    review = client.post(address, json={"text": changed, "document": draft(base)}).json()
    assert len(review["changes"]) == 1
    # Nothing is saved by looking.
    assert client.get(f"/api/documents/{base['id']}").json() == base
    other = client.post("/api/sample").json()
    answer = client.post(
        f"/api/documents/{other['id']}/markdown-review",
        json={"text": text, "document": draft(other)},
    )
    assert answer.status_code == 422 and base["title"] in answer.json()["detail"]
