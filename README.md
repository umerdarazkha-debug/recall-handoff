# recall-handoff

Three small tools for working across sessions and across AI tools.

1. Recall: search your own past Claude Code sessions, ChatGPT export and Markdown notes from one local index. A decisions mode lists lines like "we decided to use SQLite" and "never commit the .env file".
2. Handoff: turn a session transcript into a short Markdown brief any tool or person can pick up: files changed, commands, open TODOs, decisions, errors.
3. Rules sync: write `CLAUDE.md`, `AGENTS.md` and `.cursor/rules/project.mdc` from one source file and see drift when someone edits one by hand. Dry run by default.

## Install

```bash
git clone https://github.com/umerdarazkha-debug/recall-handoff ~/.claude/skills/recall-handoff
```

Copy to `~/.claude/skills/recall-handoff/`. Python 3.9+ standard library only.

## Use

Ask Claude: "index my notes folder and find what we decided about pricing", "write a handoff for this session", "sync my rules files". Scripts: `scripts/index.py`, `scripts/search.py`, `scripts/handoff.py`, `scripts/sync_rules.py` (each has `--help`).

## Limits

See `references/formats.md`. Formats are observed, not formally specified. Decision and error detection is keyword based.

## Tests

`bash tests/run.sh`. Uses synthetic transcripts, a fake ChatGPT export and fake notes only.

## License

MIT
