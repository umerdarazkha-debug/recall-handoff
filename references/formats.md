# Formats this skill reads

Checked 2026-11-26. None of these is a formally versioned public schema. Parsers skip what they do not recognise.

## Claude Code transcript (.jsonl)

Claude Code writes one file per session, one JSON object per line. Public docs (hooks) say hooks receive a `transcript_path` pointing at this file. Fields used here:

- `type`: `user`, `assistant` (others such as `summary` are ignored)
- `timestamp`, `sessionId`, `cwd`, `isMeta`
- `message.role`, `message.content`: a string, or a list of blocks
  - `{"type":"text","text":"..."}`
  - `{"type":"tool_use","id":"...","name":"Bash","input":{"command":"..."}}`
  - `{"type":"tool_result","tool_use_id":"...","content":"..." ,"is_error":true}`
- Tool names used: `Write`, `Edit`, `MultiEdit`, `NotebookEdit` (files changed), `Read` (files read), `Bash` (commands), `TodoWrite` (todos with `content` and `status`).

## ChatGPT export (conversations.json)

From Settings, Data controls, Export data. A JSON list (newer exports may split into `conversations-NNN.json`). Per conversation: `title`, `create_time` (epoch seconds), `id` or `conversation_id`, `current_node`, and `mapping`, a dict of node id to `{id, message, parent, children}`. A message has `author.role`, `create_time`, and `content.parts` (list of strings or objects). The visible thread is found by walking `parent` from `current_node` to the root. Branches from edits and regenerations are siblings, so only the current path is indexed.
Sources are community write-ups, not an official OpenAI schema.

## Cursor rules

Project rules live in `.cursor/rules/*.mdc` with frontmatter `description`, `globs`, `alwaysApply`. Source: https://cursor.com/docs/context/rules (checked 2026-11-26). Cursor also reads `AGENTS.md` and `CLAUDE.md` in the project root.
