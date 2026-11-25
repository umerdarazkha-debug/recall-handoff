"""Shared parsing for recall-handoff. Stdlib only.

Claude Code transcript (JSONL, one JSON object per line). Fields used:
  type: "user" | "assistant" | "summary" | ...
  message.role, message.content: a string, or a list of blocks:
      {"type":"text","text":...}
      {"type":"tool_use","id":...,"name":"Bash","input":{...}}
      {"type":"tool_result","tool_use_id":...,"content": str|list, "is_error": bool}
  timestamp (ISO 8601), sessionId, cwd, isMeta
Lines that do not parse, or have other shapes, are skipped.
"""
from __future__ import annotations
import json, os, re, sqlite3

DECISION_RX = re.compile(
    r"\b(decided|we will|we'll|going with|go with|settled on|don't|do not|never|always)\b", re.I)


def norm_quotes(s):
    return s.replace("’", "'").replace("‘", "'")


def decision_lines(text):
    out = []
    for ln in re.split(r"\n+|(?<=[.!?])\s+", norm_quotes(text)):
        ln = ln.strip(" -*>\t")
        if 8 <= len(ln) <= 400 and DECISION_RX.search(ln):
            out.append(ln)
    return out


def blocks(content):
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in (content or []) if isinstance(b, dict)]


def read_claude(path):
    """Yield dict(line, ts, session, cwd, role, text, tool_uses, tool_results) per transcript line."""
    stem = os.path.splitext(os.path.basename(path))[0]
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, raw in enumerate(f, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                o = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(o, dict) or o.get("type") not in ("user", "assistant") or o.get("isMeta"):
                continue
            msg = o.get("message") or {}
            texts, uses, results = [], [], []
            for b in blocks(msg.get("content")):
                t = b.get("type")
                if t == "text" and b.get("text"):
                    texts.append(b["text"])
                elif t == "tool_use":
                    uses.append(b)
                elif t == "tool_result":
                    results.append(b)
            yield {"line": n, "ts": o.get("timestamp") or "", "session": o.get("sessionId") or stem,
                   "cwd": o.get("cwd") or "", "role": msg.get("role") or o.get("type"),
                   "text": "\n".join(texts).strip(), "tool_uses": uses, "tool_results": results}


def result_text(b):
    c = b.get("content")
    if isinstance(c, str):
        return c
    return "\n".join(x.get("text", "") for x in (c or []) if isinstance(x, dict))


def connect(db):
    d = os.path.dirname(os.path.abspath(db))
    os.makedirs(d, exist_ok=True)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS sources(path TEXT PRIMARY KEY, size INTEGER, mtime REAL, kind TEXT);
    CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, path TEXT, kind TEXT, ref TEXT, title TEXT,
                                    date TEXT, role TEXT, loc TEXT, text TEXT);
    CREATE INDEX IF NOT EXISTS docs_path ON docs(path);
    """)
    if fts_available(con):
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(text, tokenize='porter unicode61')")
    return con


def fts_available(con):
    if os.environ.get("RECALL_NO_FTS"):
        return False
    try:
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _p USING fts5(x)")
        con.execute("DROP TABLE IF EXISTS _p")
        return True
    except sqlite3.OperationalError:
        return False


def fts_on(con):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='docs_fts'").fetchone()) \
        and not os.environ.get("RECALL_NO_FTS")
