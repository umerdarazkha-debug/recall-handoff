#!/usr/bin/env python3
"""Write a tool-neutral end-of-session brief (Markdown) from a Claude Code transcript .jsonl.

  handoff.py TRANSCRIPT.jsonl [--out brief.md] [--max-items 40]

Sections: goal, files changed, files read, commands run, open TODOs, decisions, errors.
It reads only the file you pass. Paths under the session's cwd are shown as ./relative,
and your home folder as ~. Review the brief before sharing it.
"""
from __future__ import annotations
import argparse, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import read_claude, result_text, decision_lines

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
ERR_RX = re.compile(r"Traceback|command not found|No such file|Permission denied|ModuleNotFoundError|"
                    r"^Error\b|\bFAILED\b|\bfatal:", re.I | re.M)
TODO_RX = re.compile(r"(?:^|\s)(?:TODO|FIXME)[:\s]+(.+)|^\s*[-*]\s*\[ \]\s*(.+)", re.M)


def short(path, cwd):
    home = os.path.expanduser("~")
    if cwd and path.startswith(cwd.rstrip("/") + "/"):
        return "./" + path[len(cwd.rstrip("/")) + 1:]
    if path.startswith(home + "/"):
        return "~/" + path[len(home) + 1:]
    return path


def uniq(seq):
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x); out.append(x)
    return out


def build(path, max_items=40):
    cwd, session, first_ts, last_ts, goal = "", "", "", "", ""
    changed, read, cmds, todos, text_todos, decisions, errors = [], [], [], {}, [], [], []
    names = {}
    for r in read_claude(path):
        cwd = cwd or r["cwd"]
        session = session or r["session"]
        first_ts = first_ts or r["ts"]
        last_ts = r["ts"] or last_ts
        if r["role"] == "user" and r["text"] and not goal:
            goal = r["text"].strip().splitlines()[0][:300]
        if r["text"]:
            for d in decision_lines(r["text"]):
                decisions.append(d)
            for m in TODO_RX.finditer(r["text"]):
                text_todos.append((m.group(1) or m.group(2)).strip())
        for b in r["tool_uses"]:
            names[b.get("id")] = b.get("name", "tool")
            i, n = b.get("input") or {}, b.get("name")
            if n in EDIT_TOOLS:
                changed.append(i.get("file_path") or i.get("notebook_path") or "")
            elif n == "Read":
                read.append(i.get("file_path", ""))
            elif n == "Bash" and i.get("command"):
                cmds.append(i["command"].strip().splitlines()[0][:200])
            elif n == "TodoWrite":
                todos = {t.get("content", ""): t.get("status", "") for t in i.get("todos", []) if isinstance(t, dict)}
        for b in r["tool_results"]:
            t = result_text(b)
            if b.get("is_error") or ERR_RX.search(t[:2000]):
                first = next((x for x in t.splitlines() if x.strip()), "")[:200]
                errors.append("%s: %s" % (names.get(b.get("tool_use_id"), "tool"), first))
    open_todos = [c for c, s in todos.items() if s != "completed" and c] + text_todos
    L = lambda xs: ["- %s" % x for x in xs[:max_items]] or ["- none"]
    out = ["# Session handoff", ""]
    out += ["- Session: %s" % session, "- Folder: %s" % short(cwd, "") if cwd else "- Folder: unknown",
            "- From: %s" % (first_ts or "unknown"), "- To: %s" % (last_ts or "unknown"), "",
            "## Goal", goal or "(no user prompt found)", "",
            "## Files changed"] + L(uniq([short(p, cwd) for p in changed if p])) + \
        ["", "## Files read"] + L(uniq([short(p, cwd) for p in read if p])) + \
        ["", "## Commands run"] + L(uniq(cmds)) + \
        ["", "## Open TODOs"] + L(uniq(open_todos)) + \
        ["", "## Decisions and rules stated"] + L(uniq(decisions)) + \
        ["", "## Errors seen"] + L(uniq(errors)) + \
        ["", "## For the next session", "Read the files above, re-run the failing commands, then continue with the open TODOs.", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--out")
    ap.add_argument("--max-items", type=int, default=40)
    a = ap.parse_args()
    if not os.path.isfile(a.transcript):
        print("ERROR: not a file: " + a.transcript, file=sys.stderr); sys.exit(2)
    md = build(a.transcript, a.max_items)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(md)
        print("wrote " + a.out)
    else:
        print(md)


if __name__ == "__main__":
    main()
