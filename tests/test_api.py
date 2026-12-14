import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

import src.db as db
from src.main import app
from src.patterns import compute_insights, extract_tags


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db.DB_PATH = str(tmp_path / "test.db")

    def fake_interpret(text):
        return f"**Símbolos**\n- reflejo del texto\n\n**Mensaje**\nCalma. ({text[:4]})"

    monkeypatch.setattr("src.main.llm.interpret", fake_interpret)
    return TestClient(app)


def test_flujo_completo(client):
    r = client.post("/api/dreams", json={"text": "Soñé con un gato azul volando"})
    assert r.status_code == 201
    dream = r.json()
    assert dream["text"] == "Soñé con un gato azul volando"
    assert "Símbolos" in dream["interpretation"]

    assert client.get(f"/api/dreams/{dream['id']}").json()["id"] == dream["id"]
    assert client.get("/api/dreams").json()[0]["id"] == dream["id"]

    r = client.post(f"/api/dreams/{dream['id']}/interpret")
    assert r.status_code == 200
    assert "Símbolos" in r.json()["interpretation"]

    assert client.delete(f"/api/dreams/{dream['id']}").status_code == 204
    assert client.get(f"/api/dreams/{dream['id']}").status_code == 404


def test_sueno_vacio_rechazado(client):
    assert client.post("/api/dreams", json={"text": "   "}).status_code == 400


def test_llm_caido_guarda_sueno_sin_interpretacion(client, monkeypatch, caplog):
    def falla(text):
        raise OSError("LLM no disponible")

    monkeypatch.setattr("src.main.llm.interpret", falla)
    with caplog.at_level("WARNING", logger="src.main"):
        r = client.post("/api/dreams", json={"text": "Soñé con una puerta abierta"})
    assert r.status_code == 201
    assert r.json()["interpretation"] is None
    assert client.get("/api/dreams").json()[0]["interpretation"] is None
    assert "sueño" in caplog.text
    assert "puerta abierta" not in caplog.text


def test_export_json_ascendente(client):
    ids = [
        client.post("/api/dreams", json={"text": f"sueño {i}"}).json()["id"]
        for i in range(3)
    ]
    r = client.get("/api/dreams/export")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["version"] == 1
    assert [d["id"] for d in data["dreams"]] == ids


def test_export_vacio(client):
    assert client.get("/api/dreams/export").json()["dreams"] == []


def test_buscar_suenos_por_texto(client):
    client.post("/api/dreams", json={"text": "Soñé con un gato azul"})
    client.post("/api/dreams", json={"text": "Soñé con una montaña"})
    res = client.get("/api/dreams", params={"q": "gato"})
    assert res.status_code == 200
    items = res.json()
    assert len(items) == 1
    assert "gato" in items[0]["text"]


def test_export_markdown_ascendente(client):
    client.post("/api/dreams", json={"text": "Primer sueño"})
    client.post("/api/dreams", json={"text": "Segundo sueño"})
    r = client.get("/api/dreams/export", params={"format": "md"})
    assert r.status_code == 200
    assert "text/markdown" in r.headers["content-type"]
    assert "oniro-suenos.md" in r.headers["content-disposition"]
    body = r.text
    assert "# Oniro" in body
    assert body.index("Primer sueño") < body.index("Segundo sueño")


def test_export_markdown_vacio(client):
    r = client.get("/api/dreams/export", params={"format": "md"})
    assert r.status_code == 200
    assert "# Oniro" in r.text


def test_export_formato_invalido(client):
    r = client.get("/api/dreams/export", params={"format": "csv"})
    assert r.status_code == 400


def test_patterns_extract_tags_and_insights():
    tags = extract_tags("Volaba sobre el mar en calma", "**Símbolos**\n- **Vuelo**: libertad\n- **Mar**: calma\n")
    assert "vuelo" in tags
    assert "mar" in tags

    offline_tags = extract_tags("Caminaba por un bosque bajo la lluvia hacia una puerta")
    assert "bosque" in offline_tags
    assert "puerta" in offline_tags

    ins = compute_insights([
        {"id": 1, "created_at": "2026-12-10 10:00:00", "lucid": True, "mood": "asombro", "tags": ["mar", "vuelo"], "interpretation": "ok"},
        {"id": 2, "created_at": "2026-12-09 10:00:00", "lucid": False, "mood": "asombro", "tags": ["mar"], "interpretation": None},
    ])
    assert ins["total_dreams"] == 2
    assert ins["lucid_count"] == 1
    assert ins["interpreted_count"] == 1
    assert ins["top_tags"][0] == {"tag": "mar", "count": 2}


def test_schema_auto_migration_from_v1_table(tmp_path):
    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(legacy_db)
    conn.execute("CREATE TABLE dreams (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, interpretation TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')))")
    conn.execute("INSERT INTO dreams (text, interpretation) VALUES (?, ?)", ("Sueño viejo", "Lectura vieja"))
    conn.commit()
    conn.close()

    db.DB_PATH = str(legacy_db)
    items = db.list_dreams()
    assert len(items) == 1
    assert items[0]["text"] == "Sueño viejo"
    assert items[0]["tags"] == []
    assert items[0]["lucid"] is False


def test_create_with_mood_lucid_lens_and_filters(client):
    r = client.post("/api/dreams", json={
        "text": "Volaba sobre el mar azul",
        "mood": "asombro",
        "lucid": True,
        "lens": "poetica",
        "tags": ["oceano"],
    })
    assert r.status_code == 201
    d = r.json()
    assert d["mood"] == "asombro"
    assert d["lucid"] is True
    assert d["lens"] == "poetica"
    assert "oceano" in d["tags"]

    client.post("/api/dreams", json={"text": "Caminaba por una calle", "mood": "calma", "lucid": False})
    assert len(client.get("/api/dreams", params={"mood": "asombro"}).json()) == 1
    assert len(client.get("/api/dreams", params={"lucid": "true"}).json()) == 1
    assert len(client.get("/api/dreams", params={"tag": "oceano"}).json()) == 1


def test_patch_dream_updates_text_and_tags(client):
    created = client.post("/api/dreams", json={"text": "Vi una puerta"}).json()
    r = client.patch(f"/api/dreams/{created['id']}", json={"text": "Vi un bosque y una puerta", "lucid": True})
    assert r.status_code == 200
    updated = r.json()
    assert "bosque" in updated["text"]
    assert updated["lucid"] is True
    assert "bosque" in updated["tags"]


def test_stream_create_dream_sse_chunks_and_persists(client, monkeypatch):
    def fake_stream(text, lens="simbolica"):
        yield "**Símbolos**\n- **Gato**: intuición\n\n"
        yield "**Mensaje**\nCalma."

    monkeypatch.setattr("src.main.llm.stream_interpret", fake_stream)
    r = client.post("/api/dreams/stream", json={"text": "Soñé con un gato negro", "mood": "misterio"})
    assert r.status_code == 200
    body = r.text
    assert "event: dream" in body
    assert "event: chunk" in body
    assert "event: done" in body

    saved = client.get("/api/dreams").json()
    assert len(saved) == 1
    assert "intuición" in saved[0]["interpretation"]


def test_stream_fallback_preserves_dream_when_llm_fails(client, monkeypatch):
    def broken_stream(text, lens="simbolica"):
        raise OSError("Ollama offline")
        yield ""

    monkeypatch.setattr("src.main.llm.stream_interpret", broken_stream)
    r = client.post("/api/dreams/stream", json={"text": "Sueño sin conexión"})
    assert r.status_code == 200
    assert "event: fallback" in r.text
    saved = client.get("/api/dreams").json()
    assert len(saved) == 1
    assert saved[0]["interpretation"] is None


def test_demo_mode_streaming_and_health(client, monkeypatch):
    monkeypatch.setenv("ONIRO_DEMO", "1")
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["mode"] == "demo"

    r = client.post("/api/dreams/stream", json={"text": "Volaba sobre el mar"})
    assert r.status_code == 200
    assert "Modo demo local" in r.text


def test_demo_seed_and_insights_endpoint(client):
    r = client.post("/api/dreams/demo-seed")
    assert r.status_code == 201
    assert r.json()["seeded"] == 4
    ins = client.get("/api/insights").json()
    assert ins["total_dreams"] == 4
    assert ins["lucid_count"] == 2
    assert len(ins["top_tags"]) > 0


def test_import_json_backup_roundtrip(client):
    payload = {
        "version": 2,
        "dreams": [
            {"text": "Sueño importado", "mood": "calma", "lucid": True, "tags": ["luz"], "interpretation": "Ok"}
        ],
    }
    r = client.post("/api/dreams/import", json=payload)
    assert r.status_code == 201
    assert r.json()["imported"] == 1
    items = client.get("/api/dreams").json()
    assert items[0]["text"] == "Sueño importado"
    assert items[0]["lucid"] is True


def test_markdown_export_includes_mood_and_tags(client):
    client.post("/api/dreams", json={"text": "Sueño en el mar", "mood": "calma", "lucid": True, "tags": ["mar"]})
    r = client.get("/api/dreams/export", params={"format": "md"})
    assert r.status_code == 200
    assert "ánimo: calma" in r.text
    assert "lúcido" in r.text
    assert "`#mar`" in r.text