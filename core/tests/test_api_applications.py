from datetime import date, timedelta

from fastapi.testclient import TestClient

from offerseer_core.app import create_app
from tests.conftest import TOKEN

BASE = {"company": "Brightloom", "role_title": "Senior Product Analyst", "channel": "referral",
        "referrer_name": "Dana K."}  # fmt: skip


def test_routes_require_token(paths, memory_keyring):
    with TestClient(create_app(paths, TOKEN)) as c:
        for method, path in [("get", "/api/applications"), ("post", "/api/applications"),
                             ("get", "/api/applications/export.csv"), ("put", "/api/settings/ghosting")]:  # fmt: skip
            assert getattr(c, method)(path).status_code == 401, path


def test_create_list_get(client):
    r = client.post("/api/applications", json=BASE)
    assert r.status_code == 201
    a = r.json()
    assert a["current_stage"] == "Applied" and a["via"] == "Referral from Dana K."
    listed = client.get("/api/applications").json()["applications"]
    assert [x["id"] for x in listed] == [a["id"]]
    assert client.get(f"/api/applications/{a['id']}").json()["fields"]["referrer_name"] == "Dana K."


def test_validation_errors_are_422(client):
    assert client.post("/api/applications", json={**BASE, "company": ""}).status_code == 422
    assert client.post("/api/applications", json={**BASE, "stage": "Declined"}).status_code == 422


def test_moves(client):
    a = client.post("/api/applications", json=BASE).json()
    r = client.post(f"/api/applications/{a['id']}/moves", json={"to_stage": "Screening"})
    assert r.status_code == 200 and r.json()["current_stage"] == "Screening"
    bad = client.post(f"/api/applications/{a['id']}/moves", json={"to_stage": "Applied"})
    assert bad.status_code == 422 and "can't move" in bad.json()["detail"]
    fix = client.post(f"/api/applications/{a['id']}/moves", json={"to_stage": "Acknowledged", "correction": True})
    assert fix.json()["current_stage"] == "Acknowledged"


def test_backdated_create_returns_ghosted(client):
    applied = (date.today() - timedelta(days=45)).isoformat()
    a = client.post("/api/applications", json={**BASE, "applied_on": applied}).json()
    assert a["current_stage"] == "Ghosted"


def test_notes_edit_delete(client):
    a = client.post("/api/applications", json=BASE).json()
    r = client.post(f"/api/applications/{a['id']}/notes", json={"text": "Salary band from Dana"})
    assert r.status_code == 201 and r.json()["timeline"][0]["kind"] == "note"
    edited = client.put(f"/api/applications/{a['id']}", json={**BASE, "role_title": "Lead Product Analyst"})
    assert edited.json()["role_title"] == "Lead Product Analyst"
    assert client.delete(f"/api/applications/{a['id']}").status_code == 204
    assert client.get(f"/api/applications/{a['id']}").status_code == 404


def test_unknown_application_is_404(client):
    assert client.post("/api/applications/nope/moves", json={"to_stage": "Screening"}).status_code == 404


def test_csv_and_suggestions(client):
    client.post("/api/applications", json=BASE)
    r = client.get("/api/applications/export.csv")
    assert r.headers["content-type"].startswith("text/csv")
    assert "Brightloom" in r.text
    assert client.get("/api/applications/suggestions").json()["referrers"] == ["Dana K."]


def test_ghosting_settings(client):
    assert client.get("/api/settings/ghosting").json() == {"after_apply_days": 30, "after_interview_days": 14}
    assert (
        client.put("/api/settings/ghosting", json={"after_apply_days": 0, "after_interview_days": 14}).status_code
        == 422
    )
    r = client.put("/api/settings/ghosting", json={"after_apply_days": 21, "after_interview_days": 10})
    assert r.json()["after_apply_days"] == 21
