import logging
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src import db, llm

app = FastAPI(title="oniro")
logger = logging.getLogger(__name__)


class DreamIn(BaseModel):
    text: str


def _as_dict(dream_id):
    dream = db.get_dream(dream_id)
    if dream is None:
        raise HTTPException(404, "Sueño no encontrado")
    return dream


@app.post("/api/dreams", status_code=201)
def create_dream(payload: DreamIn):
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "El sueño no puede estar vacío")
    dream_id = db.create_dream(text)
    try:
        db.set_interpretation(dream_id, llm.interpret(text))
    except Exception as e:
        # El sueño se guarda igual; el texto no va al log.
        logger.warning("Interpretación falló para el sueño %s: %s", dream_id, e)
    return _as_dict(dream_id)


@app.post("/api/dreams/{dream_id}/interpret")
def reinterpret(dream_id: int):
    dream = _as_dict(dream_id)
    db.set_interpretation(dream_id, llm.interpret(dream["text"]))
    return _as_dict(dream_id)


@app.get("/api/dreams")
def get_dreams(q: str | None = None):
    return db.list_dreams(q=q)


@app.get("/api/dreams/export")
def export_dreams(format: str = "json"):
    # Declarada antes de /{dream_id}: si no, FastAPI intenta parsear "export".
    fmt = format.lower().strip()
    dreams = db.list_dreams()[::-1]  # ascendente por id
    if fmt == "json":
        payload = {
            "version": 1,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "dreams": dreams,
        }
        return JSONResponse(
            payload,
            headers={"Content-Disposition": 'attachment; filename="oniro-suenos.json"'},
        )
    if fmt == "md":
        lines = ["# Oniro — Diario de sueños", ""]
        for d in dreams:
            lines.append(f"## #{d['id']} — {d['created_at']}")
            lines.append("")
            lines.append(d["text"])
            lines.append("")
            lines.append(d["interpretation"] or "_Sin interpretación_")
            lines.append("")
        return PlainTextResponse(
            "\n".join(lines),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="oniro-suenos.md"'},
        )
    raise HTTPException(400, "Formato no soportado (usa json o md)")


@app.get("/api/dreams/{dream_id}")
def get_dream(dream_id: int):
    return _as_dict(dream_id)


@app.delete("/api/dreams/{dream_id}", status_code=204)
def delete_dream(dream_id: int):
    db.delete_dream(dream_id)


app.mount("/", StaticFiles(directory="web", html=True), name="web")