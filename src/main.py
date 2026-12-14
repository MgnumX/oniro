import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src import db, llm
from src.patterns import compute_insights, extract_tags

app = FastAPI(title="oniro", version="2.0.0")
logger = logging.getLogger(__name__)


class DreamIn(BaseModel):
    text: str
    mood: str | None = None
    lucid: bool = False
    tags: list[str] = []
    lens: str = "simbolica"


class DreamPatch(BaseModel):
    text: str | None = None
    mood: str | None = None
    lucid: bool | None = None
    tags: list[str] | None = None


class InterpretIn(BaseModel):
    lens: str | None = None


def _as_dict(dream_id: int) -> dict:
    dream = db.get_dream(dream_id)
    if dream is None:
        raise HTTPException(404, "Sueño no encontrado")
    return dream


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/api/health")
def get_health():
    return llm.check_health()


@app.get("/api/insights")
def get_insights():
    return compute_insights(db.list_dreams())


@app.post("/api/dreams", status_code=201)
def create_dream(payload: DreamIn):
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "El sueño no puede estar vacío")

    initial_tags = extract_tags(text, manual_tags=payload.tags)
    dream_id = db.create_dream(
        text,
        mood=payload.mood,
        lucid=payload.lucid,
        tags=initial_tags,
        lens=payload.lens or "simbolica",
    )
    try:
        reading = llm.interpret(text) if payload.lens == "simbolica" else llm.interpret(text, lens=payload.lens)
        tags = extract_tags(text, reading, manual_tags=payload.tags)
        db.set_interpretation(dream_id, reading, tags=tags)
    except Exception as e:
        # El sueño se guarda igual; el texto no va al log.
        logger.warning("Interpretación falló para el sueño %s: %s", dream_id, e)
    return _as_dict(dream_id)


@app.post("/api/dreams/stream")
def create_dream_stream(payload: DreamIn):
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "El sueño no puede estar vacío")

    lens = payload.lens or "simbolica"
    initial_tags = extract_tags(text, manual_tags=payload.tags)
    dream_id = db.create_dream(
        text,
        mood=payload.mood,
        lucid=payload.lucid,
        tags=initial_tags,
        lens=lens,
    )
    saved = _as_dict(dream_id)

    def event_stream():
        yield _sse("dream", saved)
        chunks: list[str] = []
        try:
            for delta in llm.stream_interpret(text, lens=lens):
                chunks.append(delta)
                yield _sse("chunk", {"delta": delta})
            full = "".join(chunks).strip()
            tags = extract_tags(text, full, manual_tags=payload.tags)
            db.set_interpretation(dream_id, full, tags=tags, lens=lens)
            yield _sse("done", _as_dict(dream_id))
        except Exception as e:
            logger.warning("Streaming falló para el sueño %s: %s", dream_id, e)
            yield _sse("fallback", {"dream": _as_dict(dream_id), "error": "LLM no disponible"})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.post("/api/dreams/{dream_id}/interpret")
def reinterpret(dream_id: int, payload: InterpretIn | None = None):
    dream = _as_dict(dream_id)
    lens = (payload.lens if payload and payload.lens else None) or dream.get("lens") or "simbolica"
    reading = llm.interpret(dream["text"]) if lens == "simbolica" else llm.interpret(dream["text"], lens=lens)
    tags = extract_tags(dream["text"], reading, manual_tags=dream.get("tags"))
    db.set_interpretation(dream_id, reading, tags=tags, lens=lens)
    return _as_dict(dream_id)


@app.post("/api/dreams/{dream_id}/interpret/stream")
def reinterpret_stream(dream_id: int, payload: InterpretIn | None = None):
    dream = _as_dict(dream_id)
    lens = (payload.lens if payload and payload.lens else None) or dream.get("lens") or "simbolica"

    def event_stream():
        yield _sse("dream", dream)
        chunks: list[str] = []
        try:
            for delta in llm.stream_interpret(dream["text"], lens=lens):
                chunks.append(delta)
                yield _sse("chunk", {"delta": delta})
            full = "".join(chunks).strip()
            tags = extract_tags(dream["text"], full, manual_tags=dream.get("tags"))
            db.set_interpretation(dream_id, full, tags=tags, lens=lens)
            yield _sse("done", _as_dict(dream_id))
        except Exception as e:
            logger.warning("Reinterpretación stream falló para %s: %s", dream_id, e)
            yield _sse("fallback", {"dream": _as_dict(dream_id), "error": "LLM no disponible"})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.patch("/api/dreams/{dream_id}")
def patch_dream(dream_id: int, payload: DreamPatch):
    existing = _as_dict(dream_id)
    new_text = payload.text.strip() if payload.text is not None else None
    if new_text == "":
        raise HTTPException(400, "El sueño no puede estar vacío")

    tags = payload.tags
    if new_text is not None and tags is None:
        tags = extract_tags(new_text, existing.get("interpretation"))

    return db.update_dream(
        dream_id,
        text=new_text,
        mood=payload.mood,
        lucid=payload.lucid,
        tags=tags,
    )


@app.get("/api/dreams")
def get_dreams(q: str | None = None, tag: str | None = None, mood: str | None = None, lucid: bool | None = None):
    return db.list_dreams(q=q, tag=tag, mood=mood, lucid=lucid)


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
            meta_parts = [d["created_at"]]
            if d.get("mood"):
                meta_parts.append(f"ánimo: {d['mood']}")
            if d.get("lucid"):
                meta_parts.append("lúcido")
            lines.append(f"## #{d['id']} — {' · '.join(meta_parts)}")
            lines.append("")
            lines.append(d["text"])
            lines.append("")
            if d.get("tags"):
                lines.append("Etiquetas: " + ", ".join(f"`#{t}`" for t in d["tags"]))
                lines.append("")
            lines.append(d["interpretation"] or "_Sin interpretación_")
            lines.append("")
        return PlainTextResponse(
            "\n".join(lines),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="oniro-suenos.md"'},
        )
    raise HTTPException(400, "Formato no soportado (usa json o md)")


@app.post("/api/dreams/import", status_code=201)
def import_backup(payload: dict):
    entries = payload.get("dreams")
    if not isinstance(entries, list):
        raise HTTPException(400, "Respaldo inválido: falta la lista 'dreams'")
    imported = db.import_dreams(entries)
    return {"imported": imported}


@app.post("/api/dreams/demo-seed", status_code=201)
def seed_demo_dreams():
    if db.list_dreams():
        return {"seeded": 0}
    now = datetime.now(timezone.utc)
    samples = [
        {
            "text": "Caminaba por una casa antigua junto al mar y cada puerta abría hacia una escalera llena de luz dorada.",
            "mood": "asombro",
            "lucid": True,
            "lens": "simbolica",
            "days_ago": 0,
        },
        {
            "text": "Volaba sobre un bosque cubierto de lluvia suave mientras un gato negro me guiaba hacia un reloj detenido.",
            "mood": "misterio",
            "lucid": True,
            "lens": "poetica",
            "days_ago": 1,
        },
        {
            "text": "Tomaba un tren nocturno por una ciudad en calma; en la ventana vi el reflejo del mar bajo la luna.",
            "mood": "nostalgia",
            "lucid": False,
            "lens": "simbolica",
            "days_ago": 2,
        },
        {
            "text": "Frente a un espejo de agua intentaba recordar el nombre de una puerta que llevaba a mi infancia.",
            "mood": "calma",
            "lucid": False,
            "lens": "analitica",
            "days_ago": 3,
        },
    ]
    for s in samples:
        dt = (now - timedelta(days=s["days_ago"])).strftime("%Y-%m-%d %H:%M:%S")
        reading = "".join(llm.demo_interpret_chunks(s["text"], lens=s["lens"]))
        tags = extract_tags(s["text"], reading)
        db.create_dream(
            s["text"],
            mood=s["mood"],
            lucid=s["lucid"],
            tags=tags,
            lens=s["lens"],
            created_at=dt,
            interpretation=reading,
        )
    return {"seeded": len(samples)}


@app.get("/api/dreams/{dream_id}")
def get_dream(dream_id: int):
    return _as_dict(dream_id)


@app.delete("/api/dreams/{dream_id}", status_code=204)
def delete_dream(dream_id: int):
    db.delete_dream(dream_id)


app.mount("/", StaticFiles(directory="web", html=True), name="web")
