#!/usr/bin/env python3
"""Generate CLAUDE.md, AGENTS.md and .cursor/rules/project.mdc from one rules file, and report drift.

  sync_rules.py --source RULES.md [--root DIR] [--apply]

Default is a dry run: it prints status and a diff for every target and writes nothing.
--apply writes missing or drifted targets (a drifted file is first copied to <file>.bak).
Exit code: 0 everything in sync (or applied), 1 drift or missing in a dry run, 2 bad input.
"""
from __future__ import annotations
import argparse, difflib, os, re, shutil, sys

MARK = "<!-- generated from %s by sync_rules.py. Edit the source file, not this one. -->"
TARGETS = ["CLAUDE.md", "AGENTS.md", os.path.join(".cursor", "rules", "project.mdc")]
MDC_HEAD = "---\ndescription: Project rules\nglobs:\nalwaysApply: true\n---\n"


def render(target, body, src_name):
    mark = MARK % src_name
    if target.endswith(".mdc"):
        return MDC_HEAD + mark + "\n\n" + body
    return mark + "\n\n" + body


def body_of(text):
    t = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    t = re.sub(r"<!-- generated from .*? -->\n*", "", t, count=1)
    return t.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if not os.path.isfile(a.source):
        print("ERROR: source not found: " + a.source, file=sys.stderr); sys.exit(2)
    body = open(a.source, encoding="utf-8").read().strip() + "\n"
    if len(body.strip()) < 3:
        print("ERROR: source is empty", file=sys.stderr); sys.exit(2)
    src_name = os.path.basename(a.source)
    state, bad = {}, 0
    for t in TARGETS:
        p = os.path.join(a.root, t)
        want = render(t, body, src_name)
        if not os.path.exists(p):
            state[t] = "MISSING"; bad += 1
            print("%-28s MISSING" % t)
            continue
        have = open(p, encoding="utf-8").read()
        if have == want:
            state[t] = "IN SYNC"
            print("%-28s IN SYNC" % t)
        else:
            state[t] = "DRIFT"; bad += 1
            print("%-28s DRIFT (differs from %s)" % (t, src_name))
            for ln in difflib.unified_diff(want.splitlines(), have.splitlines(), "expected", "actual", lineterm="", n=1):
                print("    " + ln)
    existing = {t: body_of(open(os.path.join(a.root, t), encoding="utf-8").read())
                for t in TARGETS if os.path.exists(os.path.join(a.root, t))}
    names = sorted(existing)
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            if existing[x] != existing[y]:
                print("drift between targets: %s and %s have different rule text" % (x, y))
    if not a.apply:
        if bad:
            print("\ndry run: nothing written. Run again with --apply to write the %d target(s) above." % bad)
        sys.exit(1 if bad else 0)
    for t in TARGETS:
        if state[t] == "IN SYNC":
            continue
        p = os.path.join(a.root, t)
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        if state[t] == "DRIFT":
            shutil.copy2(p, p + ".bak")
        open(p, "w", encoding="utf-8").write(render(t, body, src_name))
        print("wrote " + t + (" (old copy saved as %s.bak)" % t if state[t] == "DRIFT" else ""))
    sys.exit(0)


if __name__ == "__main__":
    main()
