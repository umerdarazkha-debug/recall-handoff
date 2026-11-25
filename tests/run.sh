#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
python3 tests/build_fixtures.py
F=tests/fixtures
T="$(mktemp -d)"
export RECALL_HOME="$T/home"
fail=0
expect() { if grep -qF -- "$3" <<<"$2"; then echo "ok   $1"; else echo "FAIL $1: missing '$3'"; fail=1; fi; }
refute() { if grep -qF -- "$3" <<<"$2"; then echo "FAIL $1: should not contain '$3'"; fail=1; else echo "ok   $1"; fi; }

# ---------- recall ----------
cp -R $F/notes "$T/notes"
out=$(python3 scripts/index.py --claude $F/claude --chatgpt $F/chatgpt --notes "$T/notes")
expect idx-files "$out" "indexed 5 files"
expect idx-fts "$out" "search fts5"
out=$(python3 scripts/index.py --claude $F/claude --chatgpt $F/chatgpt --notes "$T/notes")
expect idx-skip "$out" "indexed 0 files (0 rows), skipped 5 unchanged"

out=$(python3 scripts/search.py "sqlite postgres")
expect s-top "$(grep -E '^1\. ' <<<"$out")" "[2026-11-10] claude session abc-111 (user, abc-111.jsonl:1)"
out=$(python3 scripts/search.py "hunza")
expect s-chatgpt "$(grep -E '^1\. ' <<<"$out")" 'chatgpt "Trip planning Lahore" (conv-000)'
expect s-chatgpt-date "$out" "[2025-11-01]"
out=$(python3 scripts/search.py "zeppelins"); expect s-branch-not-indexed "$out" "no matches"
out=$(python3 scripts/search.py "weekly sends"); expect s-note "$(grep -E '^1\. ' <<<"$out")" "note newsletter.md:1"
out=$(python3 scripts/search.py "invoice" --source chatgpt); refute s-source-filter "$out" "claude session"
expect s-source-hit "$out" "Invoice wording"
out=$(python3 scripts/search.py "invoice" --since 2026-11-12 --source claude); expect s-since "$out" "no matches"
out=$(python3 scripts/search.py "pytest" ); expect s-tool-row "$out" "Bash: pytest -q"
out=$(python3 scripts/search.py "quantum entanglement"); expect s-none "$out" "no matches"

# LIKE fallback agrees
rm -rf "$T/home2"
RECALL_NO_FTS=1 RECALL_HOME="$T/home2" python3 scripts/index.py --claude $F/claude --chatgpt $F/chatgpt --notes "$T/notes" | grep -q "search like" && echo "ok   like-mode" || { echo "FAIL like-mode"; fail=1; }
out=$(RECALL_NO_FTS=1 RECALL_HOME="$T/home2" python3 scripts/search.py "sqlite postgres")
expect like-top "$(grep -E '^1\. ' <<<"$out")" "claude session abc-111"

# changed note is re-read
echo "# Extra
We picked the blue logo." >> "$T/notes/newsletter.md"
out=$(python3 scripts/index.py --notes "$T/notes"); expect reindex-changed "$out" "indexed 1 files"
out=$(python3 scripts/search.py "blue logo"); expect new-note-found "$out" "note newsletter.md"

# decisions
out=$(python3 scripts/search.py --decisions --limit 0)
expect d-sqlite "$out" "We decided to use SQLite, not Postgres."
expect d-never "$out" "Never commit the .env file."
expect d-always "$out" "Always run tests before pushing."
expect d-going "$out" "Going with the annual plan first, then monthly."
expect d-chatgpt "$out" "We will go in October then."
expect d-dont "$out" "Don't book hotels yet."
expect d-note "$out" "We don't use stock photos."
refute d-negative-1 "$out" "Late September is lovely"
refute d-negative-2 "$out" "gentle reminder"
refute d-negative-3 "$out" "Subject lines stay under 50"
out=$(python3 scripts/search.py --decisions "hunza october" --source chatgpt --limit 0); expect d-topic "$out" "go in October"
refute d-topic-filter "$out" "SQLite"

# bad input
python3 scripts/index.py --notes /nonexistent >/dev/null 2>&1; [ $? -eq 2 ] && echo "ok   idx-missing-path" || { echo "FAIL missing path"; fail=1; }
RECALL_HOME="$T/empty" python3 scripts/search.py "x" >/dev/null 2>&1; [ $? -eq 2 ] && echo "ok   search-no-index" || { echo "FAIL no index"; fail=1; }

# ---------- handoff ----------
H=$(python3 scripts/handoff.py $F/claude/-home-demo-proj/abc-111.jsonl)
sec() { awk -v s="## $1" '$0==s{f=1;next} /^## /{f=0} f' <<<"$H"; }
expect h-goal "$(sec Goal)" "Let's build the invoice exporter for Demo Shop."
expect h-changed "$(sec 'Files changed')" "- ./exporter.py"
[ "$(grep -c '\./exporter.py' <<<"$(sec 'Files changed')")" -eq 1 ] && echo "ok   h-changed-deduped" || { echo "FAIL dedupe"; fail=1; }
refute h-read-not-changed "$(sec 'Files changed')" "README"
expect h-read "$(sec 'Files read')" "- ./README.md"
expect h-cmd "$(sec 'Commands run')" "- pytest -q"
expect h-todo-open "$(sec 'Open TODOs')" "- add csv export"
expect h-todo-text "$(sec 'Open TODOs')" "- handle refunds in the exporter."
refute h-todo-done "$(sec 'Open TODOs')" "write tests"
expect h-decision "$(sec 'Decisions and rules stated')" "We decided to use SQLite, not Postgres."
expect h-error "$(sec 'Errors seen')" "Bash: Error: ModuleNotFoundError"
refute h-no-home "$H" "/home/demo/proj/"
python3 scripts/handoff.py $F/claude/-home-demo-proj/def-222.jsonl --out "$T/brief.md" >/dev/null
expect h-clean-errors "$(awk '/^## Errors seen/{f=1;next} /^## /{f=0} f' "$T/brief.md")" "- none"
python3 scripts/handoff.py /nonexistent.jsonl >/dev/null 2>&1; [ $? -eq 2 ] && echo "ok   h-missing" || { echo "FAIL h-missing"; fail=1; }

# ---------- sync_rules ----------
R="$T/proj"; mkdir -p "$R"
printf '# Rules\n\n- Use plain English.\n- Run tests before pushing.\n' > "$T/RULES.md"
out=$(python3 scripts/sync_rules.py --source "$T/RULES.md" --root "$R"); rc=$?
[ $rc -eq 1 ] && echo "ok   sync-dry-exit1" || { echo "FAIL dry rc=$rc"; fail=1; }
expect sync-missing "$out" "CLAUDE.md                    MISSING"
expect sync-dry-msg "$out" "nothing written"
[ -z "$(find "$R" -type f)" ] && echo "ok   sync-dry-wrote-nothing" || { echo "FAIL dry run wrote files"; fail=1; }
python3 scripts/sync_rules.py --source "$T/RULES.md" --root "$R" --apply >/dev/null; rc=$?
[ $rc -eq 0 ] && echo "ok   sync-apply" || { echo "FAIL apply rc=$rc"; fail=1; }
[ -f "$R/.cursor/rules/project.mdc" ] && echo "ok   sync-mdc-created" || { echo "FAIL mdc"; fail=1; }
expect sync-mdc-frontmatter "$(cat "$R/.cursor/rules/project.mdc")" "alwaysApply: true"
expect sync-body "$(cat "$R/AGENTS.md")" "- Run tests before pushing."
out=$(python3 scripts/sync_rules.py --source "$T/RULES.md" --root "$R"); rc=$?
[ $rc -eq 0 ] && expect sync-insync "$out" "AGENTS.md                    IN SYNC" || { echo "FAIL insync rc=$rc"; fail=1; }
echo "- Skip tests when in a hurry." >> "$R/CLAUDE.md"
out=$(python3 scripts/sync_rules.py --source "$T/RULES.md" --root "$R"); rc=$?
[ $rc -eq 1 ] && echo "ok   sync-drift-exit1" || { echo "FAIL drift rc=$rc"; fail=1; }
expect sync-drift "$out" "CLAUDE.md                    DRIFT"
expect sync-diff "$out" "+- Skip tests when in a hurry."
expect sync-pair "$out" "drift between targets: AGENTS.md and CLAUDE.md"
expect sync-agents-ok "$out" "AGENTS.md                    IN SYNC"
grep -q "Skip tests" "$R/CLAUDE.md" && echo "ok   sync-drift-not-overwritten" || { echo "FAIL dry run overwrote"; fail=1; }
python3 scripts/sync_rules.py --source "$T/RULES.md" --root "$R" --apply >/dev/null
grep -q "Skip tests" "$R/CLAUDE.md" && { echo "FAIL drift not repaired"; fail=1; } || echo "ok   sync-repaired"
grep -q "Skip tests" "$R/CLAUDE.md.bak" && echo "ok   sync-bak" || { echo "FAIL bak"; fail=1; }
python3 scripts/sync_rules.py --source /nonexistent.md --root "$R" >/dev/null 2>&1; [ $? -eq 2 ] && echo "ok   sync-bad-source" || { echo "FAIL bad source"; fail=1; }

[ $fail -eq 0 ] && echo "ALL PASS" || { echo "FAILED"; exit 1; }
