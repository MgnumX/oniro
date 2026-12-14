"""Pure dream motif extraction and pattern-atlas analytics."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import re
import unicodedata
from typing import Any

MOODS = ("calma", "asombro", "inquietud", "nostalgia", "lucidez", "misterio")
LENSES = ("simbolica", "poetica", "analitica")

MOTIF_LEXICON: dict[str, tuple[str, ...]] = {
    "agua": ("agua", "rio", "lago", "lluvia", "llover", "inundacion"),
    "mar": ("mar", "oceano", "ola", "olas", "playa", "marea"),
    "vuelo": ("volar", "volaba", "volando", "vuelo", "alas", "cielo", "nubes"),
    "casa": ("casa", "habitacion", "cuarto", "pasillo", "edificio", "techo"),
    "puerta": ("puerta", "llave", "ventana", "umbral", "cerradura"),
    "escalera": ("escalera", "escaleras", "subir", "bajar", "ascensor"),
    "bosque": ("bosque", "arbol", "arboles", "selva", "montana", "sendero"),
    "fuego": ("fuego", "llamas", "incendio", "braza", "ceniza"),
    "espejo": ("espejo", "reflejo", "rostro", "imagen"),
    "viaje": ("tren", "avion", "bus", "camino", "carretera", "viaje", "estacion"),
    "ciudad": ("ciudad", "calle", "calles", "plaza", "metro", "puente"),
    "animal": ("gato", "perro", "pajaro", "ave", "lobo", "serpiente", "caballo", "pez"),
    "noche": ("noche", "luna", "estrellas", "oscuridad", "penumbra"),
    "luz": ("luz", "sol", "amanecer", "dorado", "brillo", "faro"),
    "tiempo": ("reloj", "hora", "prisa", "tarde", "pasado", "infancia"),
    "caida": ("caer", "caia", "caida", "abismo", "precipicio"),
}


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def extract_tags(
    dream_text: str,
    interpretation: str | None = None,
    manual_tags: list[str] | None = None,
) -> list[str]:
    """Extract up to 6 normalized symbol/theme tags from manual tags, interpretation, and text."""
    seen: list[str] = []

    def _add(raw: str) -> None:
        cleaned = re.sub(r"[^a-z0-9áéíóúñü\- ]", "", raw.strip().lower())
        cleaned = _norm(cleaned).strip("- ")
        if not cleaned or len(cleaned) < 2:
            return
        word = cleaned.split()[0]
        if len(word) >= 3 and word not in seen:
            seen.append(word)

    for t in manual_tags or []:
        _add(t)

    if interpretation:
        # Look for bullet items under Símbolos or Temas sections
        sec_match = re.findall(
            r"\*\*(?:S[íi]mbolos|Temas)\*\*([\s\S]*?)(?=\n\*\*|\Z)",
            interpretation,
            flags=re.IGNORECASE,
        )
        for block in sec_match:
            for bullet in re.findall(r"^\s*[-•*]\s*\*{0,2}([^:\n*]+)", block, flags=re.MULTILINE):
                _add(bullet)
                if len(seen) >= 6:
                    return seen[:6]

    norm_text = _norm(f"{dream_text} {interpretation or ''}")
    tokens = set(re.findall(r"[a-z]+", norm_text))
    for tag, keywords in MOTIF_LEXICON.items():
        if any(kw in tokens for kw in keywords):
            if tag not in seen:
                seen.append(tag)
            if len(seen) >= 6:
                break

    return seen[:6]


def _parse_utc_date(iso_str: str | None):
    if not iso_str:
        return None
    try:
        clean = iso_str.strip().replace(" ", "T")
        if not clean.endswith("Z") and "+" not in clean:
            clean += "+00:00"
        return datetime.fromisoformat(clean).astimezone(timezone.utc).date()
    except ValueError:
        return None


def compute_insights(dreams: list[dict[str, Any]], today=None) -> dict[str, Any]:
    """Compute summary statistics, recurring symbols, mood breakdown, and streak."""
    total_dreams = len(dreams)
    interpreted_count = sum(1 for d in dreams if d.get("interpretation"))
    lucid_count = sum(1 for d in dreams if d.get("lucid"))

    tag_counter: Counter[str] = Counter()
    mood_counter: Counter[str] = Counter()
    active_dates = set()

    for d in dreams:
        for t in d.get("tags") or []:
            tag_counter[str(t)] += 1
        mood = d.get("mood")
        if mood:
            mood_counter[str(mood)] += 1
        dt = _parse_utc_date(d.get("created_at"))
        if dt:
            active_dates.add(dt)

    streak_days = 0
    if active_dates:
        ref = today or datetime.now(timezone.utc).date()
        cursor = ref if ref in active_dates else max(active_dates)
        if (ref - cursor).days <= 1:
            while cursor in active_dates:
                streak_days += 1
                cursor -= timedelta(days=1)

    return {
        "total_dreams": total_dreams,
        "interpreted_count": interpreted_count,
        "lucid_count": lucid_count,
        "streak_days": streak_days,
        "top_tags": [{"tag": k, "count": v} for k, v in tag_counter.most_common(12)],
        "mood_counts": [{"mood": k, "count": v} for k, v in mood_counter.most_common()],
    }
