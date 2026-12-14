from fastapi.testclient import TestClient

from offerseer_core.app import create_app
from tests.conftest import TOKEN


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["schema_version"] >= 1


def test_token_required(paths, memory_keyring):
    with TestClient(create_app(paths, TOKEN)) as c:
        assert c.get("/api/health").status_code == 401
        assert c.get("/api/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert c.get("/api/health", headers={"Authorization": TOKEN}).status_code == 401  # no "Bearer"
        assert c.get("/api/health", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200


def test_no_api_docs_exposed(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_settings(client, paths):
    s = client.get("/api/settings").json()
    assert s["data_dir"] == str(paths.data_dir)
    assert s["device"]["profile"] in ("compute", "light")
    assert s["keyring"]["available"] is True
    assert (paths.data_dir / "device.json").exists()
    assert paths.db_path.exists()


def test_profile_override(client):
    detected = client.get("/api/settings").json()["device"]["detected_profile"]
    other = "light" if detected == "compute" else "compute"
    r = client.put("/api/settings/device-profile", json={"profile_override": other})
    assert r.json() == {"profile": other, "profile_override": other}
    r = client.put("/api/settings/device-profile", json={"profile_override": None})
    assert r.json()["profile"] == detected
    assert client.put("/api/settings/device-profile", json={"profile_override": "gaming"}).status_code == 422


def test_keyring_test(client, memory_keyring):
    assert client.post("/api/settings/keyring-test").json()["ok"] is True
    assert memory_keyring.store == {}


def test_cors_allows_only_app_origins(client):
    def preflight(origin):
        headers = {"Origin": origin, "Access-Control-Request-Method": "GET"}
        return client.options("/api/health", headers=headers)

    for origin in ("wails://wails", "http://wails.localhost", "wails://wails.localhost:34115"):
        ok = preflight(origin)
        assert ok.headers.get("access-control-allow-origin") == origin
    for bad_origin in ("tauri://localhost", "wails://evil.example", "wails://wails.localhost.evil.example"):
        assert "access-control-allow-origin" not in preflight(bad_origin).headers
    bad = preflight("https://evil.example")
    assert "access-control-allow-origin" not in bad.headers


def test_data_survives_restart(paths, memory_keyring):
    with TestClient(create_app(paths, TOKEN)) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        c.put("/api/settings/device-profile", json={"profile_override": "light"})
        first_id = c.get("/api/settings").json()["device"]["id"]
    with TestClient(create_app(paths, TOKEN)) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        s = c.get("/api/settings").json()
        assert s["device"]["id"] == first_id
        assert s["device"]["profile_override"] == "light"
