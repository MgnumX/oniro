"""OpenAI-compatible & local demo LLM client with SSE streaming support."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

from src.patterns import extract_tags

LENS_PROMPTS: dict[str, str] = {
    "simbolica": (
        "Eres un intérprete de sueños creativo y empático. Interpreta el sueño "
        "del usuario en español, en Markdown, con estas secciones: **Símbolos**, "
        "**Emociones**, **Temas** y **Mensaje**. Sé cálido, simbólico y literario, "
        "nunca diagnóstico: no afirmes cuestiones médicas, psicológicas, "
        "financieras ni proféticas como hechos. Termina con una frase corta de "
        "reflexión personal."
    ),
    "poetica": (
        "Eres un escritor onírico y empático. Lee el sueño en español usando "
        "imágenes poéticas breves y claras, en Markdown con estas secciones: "
        "**Símbolos**, **Emociones**, **Temas** y **Mensaje**. Nunca hagas "
        "afirmaciones médicas, psicológicas, financieras ni proféticas."
    ),
    "analitica": (
        "Eres un analista narrativo de sueños. Desglosa el sueño en español con "
        "claridad estructurada en Markdown usando estas secciones: **Símbolos**, "
        "**Emociones**, **Temas** y **Mensaje**. Destaca tensiones, transiciones "
        "y preguntas abiertas sin diagnósticos médicos ni profecías."
    ),
}


def _config() -> dict:
    return {
        "base": os.environ.get("ONIRO_LLM_BASE", "http://localhost:11434").rstrip("/"),
        "api_key": os.environ.get("ONIRO_API_KEY", ""),
        "model": os.environ.get("ONIRO_MODEL", "llama3.2"),
        "demo": os.environ.get("ONIRO_DEMO", "").strip().lower() in {"1", "true", "yes"},
    }


def _prompt_for(lens: str) -> str:
    return LENS_PROMPTS.get((lens or "simbolica").lower(), LENS_PROMPTS["simbolica"])


def demo_interpret_chunks(dream_text: str, lens: str = "simbolica"):
    """Deterministic local demo interpretation chunks (used only when ONIRO_DEMO=1)."""
    tags = extract_tags(dream_text)
    symbol_lines = "\n".join(f"- **{t.capitalize()}**: motivo central que organiza la escena." for t in tags[:3])
    if not symbol_lines:
        symbol_lines = "- **Umbral**: transición entre lo conocido y lo que empieza a tomar forma."

    tone = {
        "poetica": "una cadencia serena que invita a mirar sin prisa",
        "analitica": "una tensión narrativa entre movimiento y pausa",
        "simbolica": "un contraste claro entre búsqueda y refugio",
    }.get(lens, "un contraste claro entre búsqueda y refugio")

    full = (
        f"**Símbolos**\n{symbol_lines}\n\n"
        f"**Emociones**\nAsombro contenido y curiosidad frente a lo inesperado, con {tone}.\n\n"
        f"**Temas**\n- Cambio de perspectiva\n- Búsqueda personal\n\n"
        f"**Mensaje**\n¿Qué parte de esta escena te pide hoy atención tranquila?\n\n"
        f"*(Modo demo local — sin LLM externo)*"
    )

    words = full.split(" ")
    for idx, word in enumerate(words):
        yield word + (" " if idx < len(words) - 1 else "")


def stream_interpret(dream_text: str, lens: str = "simbolica"):
    """Yield interpretation text chunks from demo mode or OpenAI-compatible SSE."""
    cfg = _config()
    if cfg["demo"]:
        for chunk in demo_interpret_chunks(dream_text, lens=lens):
            time.sleep(0.015)
            yield chunk
        return

    body = json.dumps(
        {
            "model": cfg["model"],
            "stream": True,
            "messages": [
                {"role": "system", "content": _prompt_for(lens)},
                {"role": "user", "content": dream_text},
            ],
        }
    ).encode()
    headers = {"Content-Type": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"

    req = urllib.request.Request(cfg["base"] + "/v1/chat/completions", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=180) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                event = json.loads(payload)
            except json.JSONDecodeError:
                continue
            delta = (
                event.get("choices", [{}])[0]
                .get("delta", {})
                .get("content")
            )
            if delta:
                yield delta


def interpret(dream_text: str, lens: str = "simbolica") -> str:
    """Synchronous interpretation via demo mode or OpenAI-compatible /v1/chat/completions."""
    cfg = _config()
    if cfg["demo"]:
        return "".join(demo_interpret_chunks(dream_text, lens=lens))

    body = json.dumps(
        {
            "model": cfg["model"],
            "stream": False,
            "messages": [
                {"role": "system", "content": _prompt_for(lens)},
                {"role": "user", "content": dream_text},
            ],
        }
    ).encode()
    headers = {"Content-Type": "application/json"}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    req = urllib.request.Request(cfg["base"] + "/v1/chat/completions", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.load(resp)
    return data["choices"][0]["message"]["content"]


def check_health() -> dict:
    """Report current LLM/demo status without blocking."""
    cfg = _config()
    if cfg["demo"]:
        return {"mode": "demo", "model": "local-demo", "base": "offline", "reachable": True}

    reachable = False
    headers = {}
    if cfg["api_key"]:
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    for path in ("/v1/models", "/api/tags"):
        try:
            req = urllib.request.Request(cfg["base"] + path, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=1.2) as resp:
                if resp.status == 200:
                    reachable = True
                    break
        except Exception:
            continue

    return {"mode": "llm", "model": cfg["model"], "base": cfg["base"], "reachable": reachable}
