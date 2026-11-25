#!/usr/bin/env python3
"""Write synthetic transcripts, a fake ChatGPT export and notes into tests/fixtures."""
import json, os
fx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
for d in ("claude/-home-demo-proj", "chatgpt", "notes"):
    os.makedirs(os.path.join(fx, d), exist_ok=True)


def line(t, ts, content, sid, cwd="/home/demo/proj", **kw):
    o = {"type": t, "timestamp": ts, "sessionId": sid, "cwd": cwd, "uuid": "u-" + ts,
         "message": {"role": t, "content": content}}
    o.update(kw)
    return json.dumps(o)


A = "abc-111"
rows = [
    line("user", "2026-11-10T09:00:00Z", "Let's build the invoice exporter for Demo Shop. We decided to use SQLite, not Postgres.", A),
    line("assistant", "2026-11-10T09:00:05Z", [
        {"type": "text", "text": "I will write exporter.py now."},
        {"type": "tool_use", "id": "t1", "name": "Write", "input": {"file_path": "/home/demo/proj/exporter.py", "content": "x"}}], A),
    line("user", "2026-11-10T09:00:06Z", [{"type": "tool_result", "tool_use_id": "t1", "content": "File created"}], A),
    line("assistant", "2026-11-10T09:01:00Z", [
        {"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "pytest -q"}}], A),
    line("user", "2026-11-10T09:01:10Z", [
        {"type": "tool_result", "tool_use_id": "t2", "is_error": True,
         "content": "Error: ModuleNotFoundError: No module named 'sqlalchemy'"}], A),
    line("assistant", "2026-11-10T09:02:00Z", [
        {"type": "tool_use", "id": "t3", "name": "Edit", "input": {"file_path": "/home/demo/proj/exporter.py", "old_string": "a", "new_string": "b"}},
        {"type": "tool_use", "id": "t4", "name": "Read", "input": {"file_path": "/home/demo/proj/README.md"}},
        {"type": "tool_use", "id": "t5", "name": "TodoWrite", "input": {"todos": [
            {"content": "add csv export", "status": "pending"}, {"content": "write tests", "status": "completed"}]}}], A),
    line("user", "2026-11-10T09:05:00Z", "Never commit the .env file. Always run tests before pushing.", A),
    line("assistant", "2026-11-10T09:05:30Z", "Noted. TODO: handle refunds in the exporter.", A),
    "this line is not json",
    line("user", "2026-11-10T09:06:00Z", "meta line", A, isMeta=True),
]
open(os.path.join(fx, "claude/-home-demo-proj/abc-111.jsonl"), "w").write("\n".join(rows) + "\n")
B = "def-222"
rows = [
    line("user", "2026-11-15T10:00:00Z", "Draft the pricing page copy for the Ayesha Traders template pack.", B, cwd="/home/demo/site"),
    line("assistant", "2026-11-15T10:00:30Z", "Here is a draft. Going with the annual plan first, then monthly.", B, cwd="/home/demo/site"),
]
open(os.path.join(fx, "claude/-home-demo-proj/def-222.jsonl"), "w").write("\n".join(rows) + "\n")


def node(i, parent, children, role=None, text=None, ts=None):
    m = None if role is None else {"id": i, "author": {"role": role}, "create_time": ts,
                                    "content": {"content_type": "text", "parts": [text]}}
    return {"id": i, "message": m, "parent": parent, "children": children}


conv1 = {"title": "Trip planning Lahore", "create_time": 1761955200.0, "update_time": 1761955300.0, "id": "conv-0001-aaaa",
         "conversation_id": "conv-0001-aaaa", "current_node": "n3",
         "mapping": {"root": node("root", None, ["n1"]),
                     "n1": node("n1", "root", ["n2", "n2b"], "user", "What is the best time to visit Hunza from Lahore?", 1761955210.0),
                     "n2": node("n2", "n1", ["n3"], "assistant", "Late September is lovely, the apricot orchards turn gold.", 1761955220.0),
                     "n2b": node("n2b", "n1", [], "assistant", "Discarded branch mentioning zeppelins.", 1761955221.0),
                     "n3": node("n3", "n2", [], "user", "We will go in October then. Don't book hotels yet.", 1761955230.0)}}
conv2 = {"title": "Invoice wording", "create_time": 1762300800.0, "id": "conv-0002-bbbb", "current_node": "m2",
         "mapping": {"r": node("r", None, ["m1"]),
                     "m1": node("m1", "r", ["m2"], "user", "Rewrite this invoice reminder politely for a late payer.", 1762300810.0),
                     "m2": node("m2", "m1", [], "assistant", "Dear customer, a gentle reminder that the invoice is overdue.", 1762300820.0)}}
json.dump([conv1, conv2], open(os.path.join(fx, "chatgpt/conversations.json"), "w"))
open(os.path.join(fx, "notes/newsletter.md"), "w").write(
    "# Newsletter plan\n\nWe're going with weekly sends on Friday.\nSubject lines stay under 50 characters.\n\n"
    "# Photos\n\nWe don't use stock photos. Real screenshots only.\n")
open(os.path.join(fx, "notes/groceries.txt"), "w").write("milk, eggs, rice\nbuy lemons\n")
