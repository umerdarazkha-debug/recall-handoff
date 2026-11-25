#!/usr/bin/env python3
"""Search the recall index.

  search.py "query words" [--source claude|chatgpt|notes] [--since YYYY-MM-DD] [--limit 8] [--db DB] [--json]
  search.py --decisions ["optional topic words"] [--source ...] [--since ...]

Normal mode prints snippets with date, source, and a session/file reference.
Decisions mode prints single lines that contain decision words: decided, we will, we'll,
going with, go with, settled on, don't, do not, never, always.
"""
from __future__ import annotations
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, decision_lines, fts_on

STOP = set("a an the of on in with and or to at for from by is are was were it this that i we you".split())


def toks(q):
    return [w for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in STOP]


def fetch(con, q, source, since, limit, role=None):
    t = toks(q) if q else []
    where, args = [], []
    if source:
        where.append("d.kind=?"); args.append(source)
    if since:
        where.append("d.date>=?"); args.append(since)
    if role:
        where.append("d.role IN (%s)" % ",".join("?" * len(role))); args += role
    w = (" AND " + " AND ".join(where)) if where else ""
    if not t:
        rows = con.execute("SELECT d.* FROM docs d WHERE 1=1" + w + " ORDER BY d.date DESC", args).fetchall()
        return [dict(r, score=0) for r in rows[:limit]]
    if fts_on(con):
        m = " OR ".join('"%s"*' % x for x in t)
        rows = con.execute("SELECT d.*, bm25(docs_fts) AS score FROM docs_fts JOIN docs d ON d.id=docs_fts.rowid "
                           "WHERE docs_fts MATCH ?" + w + " ORDER BY score LIMIT ?", [m] + args + [limit]).fetchall()
        return [dict(r, score=round(-r["score"], 3)) for r in rows]
    out = []
    for r in con.execute("SELECT d.* FROM docs d WHERE 1=1" + w, args):
        low = r["text"].lower()
        s = sum(low.count(x) for x in t if x in low) + 5 * sum(1 for x in t if x in low)
        if s:
            out.append(dict(r, score=s))
    out.sort(key=lambda r: (-r["score"], r["date"]))
    return out[:limit]


def snippet(text, t, width=110):
    low = text.lower()
    pos = min([low.find(x) for x in t if low.find(x) >= 0] or [0])
    s = max(0, pos - width // 2)
    e = min(len(text), s + width * 2)
    return ("..." if s else "") + " ".join(text[s:e].split()) + ("..." if e < len(text) else "")


def label(r):
    if r["kind"] == "claude":
        return "claude session %s" % r["ref"]
    if r["kind"] == "chatgpt":
        return "chatgpt \"%s\" (%s)" % (r["title"], r["ref"][:8])
    return "note %s" % r["loc"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?", default="")
    ap.add_argument("--decisions", action="store_true")
    ap.add_argument("--source", choices=["claude", "chatgpt", "notes"])
    ap.add_argument("--since")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--db", default=os.path.join(os.environ.get("RECALL_HOME", os.path.join(os.path.expanduser("~"), ".recall")), "index.sqlite"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not os.path.exists(a.db):
        print("ERROR: no index at %s. Run index.py first." % a.db, file=sys.stderr)
        sys.exit(2)
    con = connect(a.db)
    if a.decisions:
        rows = fetch(con, a.query, a.source, a.since, 100000, role=["user", "note", "assistant"])
        hits = []
        for r in rows:
            for ln in decision_lines(r["text"]):
                hits.append({"date": r["date"], "label": label(r), "loc": r["loc"], "role": r["role"], "line": ln})
        hits.sort(key=lambda h: h["date"], reverse=True)
        hits = hits[:a.limit] if a.limit else hits
        if a.json:
            print(json.dumps(hits, indent=2)); return
        if not hits:
            print("no decision lines found"); return
        for h in hits:
            print("[%s] %s (%s, %s)\n    %s" % (h["date"], h["label"], h["role"], h["loc"], h["line"]))
        return
    if not a.query:
        ap.error("give a query, or --decisions")
    rows = fetch(con, a.query, a.source, a.since, a.limit)
    t = toks(a.query)
    if a.json:
        print(json.dumps([{k: r[k] for k in ("date", "kind", "ref", "title", "role", "loc", "path", "score")} |
                          {"snippet": snippet(r["text"], t)} for r in rows], indent=2)); return
    if not rows:
        print("no matches"); return
    for i, r in enumerate(rows, 1):
        print("%d. [%s] %s (%s, %s)\n   %s" % (i, r["date"], label(r), r["role"], r["loc"], snippet(r["text"], t)))


if __name__ == "__main__":
    main()
