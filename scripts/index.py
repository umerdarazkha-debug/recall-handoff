#!/usr/bin/env python3
"""Index your own past chats and notes into a local SQLite full-text index.

  index.py --claude PATH [--claude PATH2] --chatgpt EXPORT --notes DIR [--notes DIR2] [--db DB]

  --claude   a Claude Code transcript .jsonl file, or a folder searched recursively for *.jsonl
  --chatgpt  conversations.json (or conversations-NNN.json shards), or the export folder
  --notes    folder of Markdown/text notes (.md, .markdown, .txt)
  --db       default $RECALL_HOME/index.sqlite or ~/.recall/index.sqlite

Only the paths you pass are read. Unchanged files (same size and mtime) are skipped.
"""
from __future__ import annotations
import argparse, datetime as dt, fnmatch, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, fts_on, read_claude


def default_db():
    return os.path.join(os.environ.get("RECALL_HOME", os.path.join(os.path.expanduser("~"), ".recall")), "index.sqlite")


def iso_date(v):
    if v is None or v == "":
        return ""
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v, dt.timezone.utc).strftime("%Y-%m-%d")
    return str(v)[:10]


def add(con, path, kind, ref, title, date, role, loc, text):
    text = text.strip()
    if not text:
        return 0
    cur = con.execute("INSERT INTO docs(path,kind,ref,title,date,role,loc,text) VALUES(?,?,?,?,?,?,?,?)",
                      (path, kind, ref, title, date, role, loc, text))
    if fts_on(con):
        con.execute("INSERT INTO docs_fts(rowid, text) VALUES(?,?)", (cur.lastrowid, text))
    return 1


def forget(con, path):
    if fts_on(con):
        for (i,) in con.execute("SELECT id FROM docs WHERE path=?", (path,)).fetchall():
            con.execute("DELETE FROM docs_fts WHERE rowid=?", (i,))
    con.execute("DELETE FROM docs WHERE path=?", (path,))


def unchanged(con, path):
    st = os.stat(path)
    r = con.execute("SELECT size, mtime FROM sources WHERE path=?", (path,)).fetchone()
    return bool(r) and r["size"] == st.st_size and abs(r["mtime"] - st.st_mtime) < 1e-3


def mark(con, path, kind):
    st = os.stat(path)
    con.execute("INSERT OR REPLACE INTO sources(path,size,mtime,kind) VALUES(?,?,?,?)", (path, st.st_size, st.st_mtime, kind))


def tool_summary(b):
    i = b.get("input") or {}
    detail = i.get("command") or i.get("file_path") or i.get("path") or i.get("pattern") or i.get("description") or ""
    return ("%s: %s" % (b.get("name", "tool"), detail)).strip()[:300]


def do_claude(con, path):
    n = 0
    for r in read_claude(path):
        if r["text"]:
            n += add(con, path, "claude", r["session"], os.path.basename(r["cwd"]) or r["session"],
                     iso_date(r["ts"]), r["role"], "%s:%d" % (os.path.basename(path), r["line"]), r["text"])
        for b in r["tool_uses"]:
            if b.get("name") in ("Bash", "Edit", "Write", "MultiEdit"):
                n += add(con, path, "claude", r["session"], os.path.basename(r["cwd"]) or r["session"],
                         iso_date(r["ts"]), "tool", "%s:%d" % (os.path.basename(path), r["line"]), tool_summary(b))
    return n


def chatgpt_messages(conv):
    mapping = conv.get("mapping") or {}
    chain, seen, node = [], set(), conv.get("current_node")
    while node and node in mapping and node not in seen:
        seen.add(node)
        chain.append(mapping[node])
        node = mapping[node].get("parent")
    chain.reverse()
    if not chain:  # no current_node: fall back to time order
        chain = sorted(mapping.values(), key=lambda n: ((n.get("message") or {}).get("create_time") or 0))
    for i, n in enumerate(chain):
        m = n.get("message")
        if not m:
            continue
        role = (m.get("author") or {}).get("role")
        if role not in ("user", "assistant"):
            continue
        parts = (m.get("content") or {}).get("parts") or []
        text = "\n".join(p for p in parts if isinstance(p, str)).strip()
        if text:
            yield i, role, m.get("create_time") or conv.get("create_time"), text


def do_chatgpt(con, path):
    try:
        convs = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("skip %s: %s" % (path, e), file=sys.stderr)
        return 0
    if isinstance(convs, dict):
        convs = convs.get("conversations") or []
    n = 0
    for c in convs:
        cid = c.get("conversation_id") or c.get("id") or ""
        title = c.get("title") or "(untitled)"
        for i, role, ts, text in chatgpt_messages(c):
            n += add(con, path, "chatgpt", cid, title, iso_date(ts), role, "msg %d" % i, text)
    return n


def do_notes(con, path):
    n, heading, buf, start = 0, "", [], 1

    def flush(end):
        nonlocal n, buf
        txt = "\n".join(buf).strip()
        if txt:
            n += add(con, path, "notes", os.path.basename(path), heading or os.path.basename(path), mdate,
                     "note", "%s:%d" % (os.path.basename(path), start), (heading + "\n" if heading else "") + txt)
        buf = []

    mdate = dt.datetime.fromtimestamp(os.stat(path).st_mtime).strftime("%Y-%m-%d")
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if re.match(r"^#{1,6}\s", line):
                flush(ln)
                heading, start = line.lstrip("# ").strip(), ln
            elif not line.strip():
                if sum(len(x) for x in buf) > 600:
                    flush(ln)
                    start = ln + 1
                else:
                    buf.append("")
            else:
                if not buf:
                    start = ln
                buf.append(line)
    flush(0)
    return n


def files_under(p, patterns):
    if os.path.isfile(p):
        return [p]
    out = []
    for root, _, names in os.walk(p):
        for nme in names:
            if any(fnmatch.fnmatch(nme.lower(), pat) for pat in patterns):
                out.append(os.path.join(root, nme))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--claude", action="append", default=[])
    ap.add_argument("--chatgpt", action="append", default=[])
    ap.add_argument("--notes", action="append", default=[])
    ap.add_argument("--db", default=default_db())
    a = ap.parse_args()
    if not (a.claude or a.chatgpt or a.notes):
        ap.error("give at least one of --claude, --chatgpt, --notes")
    con = connect(a.db)
    jobs = []
    for p in a.claude:
        jobs += [(f, "claude", do_claude) for f in files_under(p, ["*.jsonl"])]
    for p in a.chatgpt:
        fs = files_under(p, ["conversations*.json"]) if os.path.isdir(p) else [p]
        jobs += [(f, "chatgpt", do_chatgpt) for f in fs]
    for p in a.notes:
        jobs += [(f, "notes", do_notes) for f in files_under(p, ["*.md", "*.markdown", "*.txt"])]
    missing = [p for p in a.claude + a.chatgpt + a.notes if not os.path.exists(p)]
    if missing:
        print("ERROR: not found: " + ", ".join(missing), file=sys.stderr)
        sys.exit(2)
    done = skipped = rows = 0
    for f, kind, fn in jobs:
        f = os.path.abspath(f)
        if unchanged(con, f):
            skipped += 1
            continue
        forget(con, f)
        rows += fn(con, f)
        mark(con, f, kind)
        con.commit()
        done += 1
    print("indexed %d files (%d rows), skipped %d unchanged, search %s" % (done, rows, skipped, "fts5" if fts_on(con) else "like"))


if __name__ == "__main__":
    main()
