from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import register_exception_handlers
from app.main import _mount_frontend


def _app(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>SPA-INDEX</html>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (dist / "favicon.txt").write_text("fav")
    (tmp_path / "secret.txt").write_text("TOP-SECRET")
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/api/v1/ping")
    async def ping():
        return {"ok": True}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    _mount_frontend(app, dist)
    return TestClient(app)


def test_serves_index_assets_and_client_side_routes(tmp_path):
    c = _app(tmp_path)
    r = c.get("/")
    assert r.status_code == 200 and "SPA-INDEX" in r.text and "default-src 'self'" in r.headers["content-security-policy"]
    assert "SPA-INDEX" in c.get("/inventory/abc").text  # client-side route falls back to the app shell
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/favicon.txt").text == "fav"


def test_api_health_and_mcp_paths_are_never_shadowed(tmp_path):
    c = _app(tmp_path)
    assert c.get("/api/v1/ping").json() == {"ok": True} and c.get("/health").json() == {"status": "ok"}
    r = c.get("/api/v1/does-not-exist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert c.get("/mcp-anything").status_code == 404


def test_path_traversal_cannot_escape_the_build_directory(tmp_path):
    c = _app(tmp_path)
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt"):
        r = c.get(path)
        assert "TOP-SECRET" not in r.text, path


def test_without_a_build_the_app_still_works(tmp_path):
    app = FastAPI()
    _mount_frontend(app, tmp_path / "missing")
    assert TestClient(app).get("/").status_code == 404
