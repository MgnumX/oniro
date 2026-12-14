import json
import os
import sqlite3

DB_PATH = os.environ.get("ONIRO_DB", "oniro.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS dreams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    interpretation TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    mood TEXT,
    lucid INTEGER NOT NULL DEFAULT 0,
    tags TEXT NOT NULL DEFAULT '[]',
    lens TEXT NOT NULL DEFAULT 'simbolica'
)
"""

_MIGRATIONS = (
    ("mood", "ALTER TABLE dreams ADD COLUMN mood TEXT"),
    ("lucid", "ALTER TABLE dreams ADD COLUMN lucid INTEGER NOT NULL DEFAULT 0"),
    ("tags", "ALTER TABLE dreams ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'"),
    ("lens", "ALTER TABLE dreams ADD COLUMN lens TEXT NOT NULL DEFAULT 'simbolica'"),
)


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(_SCHEMA)
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(dreams)").fetchall()}
    for col, stmt in _MIGRATIONS:
        if col not in cols:
            conn.execute(stmt)
    return conn


def _row_to_dict(row) -> dict:
    d = dict(row)
    raw_tags = d.get("tags")
    if isinstance(raw_tags, str):
        try:
            d["tags"] = json.loads(raw_tags)
        except json.JSONDecodeError:
            d["tags"] = []
    elif not isinstance(raw_tags, list):
        d["tags"] = []
    d["lucid"] = bool(d.get("lucid", 0))
    d["mood"] = d.get("mood") or None
    d["lens"] = d.get("lens") or "simbolica"
    return d


def create_dream(
    text: str,
    *,
    mood: str | None = None,
    lucid: bool = False,
    tags: list[str] | None = None,
    lens: str = "simbolica",
    created_at: str | None = None,
    interpretation: str | None = None,
) -> int:
    tags_json = json.dumps(tags or [], ensure_ascii=False)
    with connect() as conn:
        if created_at:
            cur = conn.execute(
                "INSERT INTO dreams (text, interpretation, created_at, mood, lucid, tags, lens) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (text, interpretation, created_at, mood, int(bool(lucid)), tags_json, lens or "simbolica"),
            )
        else:
            cur = conn.execute(
                "INSERT INTO dreams (text, interpretation, mood, lucid, tags, lens) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (text, interpretation, mood, int(bool(lucid)), tags_json, lens or "simbolica"),
            )
        return cur.lastrowid


def set_interpretation(dream_id: int, interpretation: str | None, tags: list[str] | None = None, lens: str | None = None):
    with connect() as conn:
        if tags is not None and lens is not None:
            conn.execute(
                "UPDATE dreams SET interpretation = ?, tags = ?, lens = ? WHERE id = ?",
                (interpretation, json.dumps(tags, ensure_ascii=False), lens, dream_id),
            )
        elif tags is not None:
            conn.execute(
                "UPDATE dreams SET interpretation = ?, tags = ? WHERE id = ?",
                (interpretation, json.dumps(tags, ensure_ascii=False), dream_id),
            )
        else:
            conn.execute(
                "UPDATE dreams SET interpretation = ? WHERE id = ?",
                (interpretation, dream_id),
            )


def update_dream(
    dream_id: int,
    *,
    text: str | None = None,
    mood: str | None = None,
    lucid: bool | None = None,
    tags: list[str] | None = None,
    lens: str | None = None,
) -> dict | None:
    fields = []
    params = []
    if text is not None:
        fields.append("text = ?")
        params.append(text)
    if mood is not None:
        fields.append("mood = ?")
        params.append(mood or None)
    if lucid is not None:
        fields.append("lucid = ?")
        params.append(int(bool(lucid)))
    if tags is not None:
        fields.append("tags = ?")
        params.append(json.dumps(tags, ensure_ascii=False))
    if lens is not None:
        fields.append("lens = ?")
        params.append(lens)
    if fields:
        params.append(dream_id)
        with connect() as conn:
            conn.execute(f"UPDATE dreams SET {', '.join(fields)} WHERE id = ?", params)
    return get_dream(dream_id)


def get_dream(dream_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM dreams WHERE id = ?", (dream_id,)).fetchone()
    return _row_to_dict(row) if row else None


def list_dreams(
    q: str | None = None,
    *,
    tag: str | None = None,
    mood: str | None = None,
    lucid: bool | None = None,
) -> list[dict]:
    clauses = []
    params = []

    query = q.strip().lower() if q else ""
    if query:
        pattern = f"%{query}%"
        clauses.append("(lower(text) LIKE ? OR lower(COALESCE(interpretation, '')) LIKE ? OR lower(COALESCE(tags, '')) LIKE ?)")
        params.extend([pattern, pattern, pattern])

    if mood:
        clauses.append("lower(COALESCE(mood, '')) = ?")
        params.append(mood.strip().lower())

    if lucid is not None:
        clauses.append("lucid = ?")
        params.append(int(bool(lucid)))

    sql = "SELECT * FROM dreams"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC"

    with connect() as conn:
        rows = conn.execute(sql, params).fetchall()

    results = [_row_to_dict(r) for r in rows]
    if tag:
        want = tag.strip().lower()
        results = [d for d in results if want in [t.lower() for t in d.get("tags", [])]]
    return results


def import_dreams(entries: list[dict]) -> int:
    count = 0
    for item in entries:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        create_dream(
            text,
            mood=item.get("mood"),
            lucid=bool(item.get("lucid", False)),
            tags=item.get("tags") if isinstance(item.get("tags"), list) else [],
            lens=item.get("lens") or "simbolica",
            created_at=item.get("created_at"),
            interpretation=item.get("interpretation"),
        )
        count += 1
    return count


def delete_dream(dream_id: int):
    with connect() as conn:
        conn.execute("DELETE FROM dreams WHERE id = ?", (dream_id,))
