# Interface between `app/` (Claude Code) and `agents/`, `files/` (Codex)

Draft v0.1. To change it, write the proposal in `.ai-context/TASKS.md` first.

`agents` and `files` are plain Python packages. The app imports them; they open no ports and draw no UI.
All values are JSON-serialisable (dict, list, str, int, float, bool, None). Errors raise `AetherError(code, message)`,
defined in `agents/errors.py` and reused by `files`.

## agents

```python
providers() -> [ {"id": "claude" | "codex" | "antigravity", "name": str, "available": bool, "reason": str,
                  "closes": [str],
                  "models": [ {"id": str, "efforts": [str], "default_effort": str, "write": bool, "work": bool} ]} ]
start(provider, model, effort, prompt, cwd, mode="read") -> run_id        # mode: "read" | "write" | "work"
events(run_id, after=0) -> [event]                                       # only events with seq > after
approve(run_id, approval_id, allow: bool)
stop(run_id)
runs() -> [ {"run_id", "provider", "model", "effort", "status", "started", "finished", "cwd", "title"} ]
```

`event = {"seq": int, "ts": float, "run_id": str, "type": str, ...}`

| type | extra fields |
|---|---|
| `started` | `provider`, `model`, `effort`, `mode` |
| `text` | `text` |
| `tool` | `name`, `summary`, optional `path` (str) |
| `file` | `path`, `change` (`created`, `edited`, `deleted`) |
| `approval` | `approval_id`, `action`, `detail` |
| `error` | `message` |
| `finished` | `status` (`ok`, `failed`, `stopped`), `usage` (dict or None) |

Rules:
- Effort and model lists come from each provider, never one shared list.
- In read mode, `tool.path` names the requested file or folder relative to the run's `cwd`, using
  `/` separators and `.` for the directory itself. Use Claude's `Read.file_path`, `Grep.path` or
  `Glob.path`, or an explicit Codex file target. Omit the field for unknown, unverified, outside,
  closed or redacted paths. Never derive it from commands, search patterns or output.
- `read` mode cannot change files. Claude uses `--permission-mode plan`. Codex on Windows uses an MXC
  read profile for the selected workspace and `:minimal` with networking disabled. Other systems use
  `--sandbox read-only`. Test that files stay unchanged.
- Gemini (`antigravity`) has read mode only. Its model ID leaves out the effort, which is joined back for `agy --model`. `tool.path` is always omitted.
  It cannot list folders, so the prompt carries up to 400 file names. Folders with `.agents` programs or `.gemini` (also in a parent) are refused,
  because `agy` runs their hooks and MCP servers without asking. Its `search_web` tool cannot be denied: search words may leave the computer.
- `write` is offered only if the provider can ask for approval through this interface; each write run works in its own
  git worktree, so the user reviews the changes before they reach the main copy.
- `work` (K11, offered on verified Windows CLI versions when a model says `"work": true`): the agent works directly in `cwd`, without a
  worktree. Reading and changing files inside `cwd` and local build, render and test commands run without asking. These always come as
  `approval` first: push, deploy, publishing or sending anything, deleting, installing, anything outside `cwd`, and every command that is not
  known to be harmless (ask by default, never a list of bad commands only). `file` events name what changed. `app/` lets only one `work`
  run at a time into a folder or its parent. File tools refuse outside targets. Claude also rejects absolute,
  drive-qualified and parent paths in `Glob.pattern` and `Grep.glob`. Alongside the exact project commands in
  `agents/direct.py`, Claude can run the limited `ls` and `git status` forms in `agents/claude_work.py` automatically.
  These use checked local paths and fixed commands bound to the selected folder. Automatic Git status requires
  a standalone repository there and disables hooks, fsmonitor, submodules and optional index writes.
  Project tests, build tools and plugins can execute project code,
  so use trusted projects only. File events report the net changes visible at the end of the run.
  Codex exposes only AETHER tools and uses workspace-write for commands, with network access off unless
  explicitly approved for a command. Claude uses a restricted stream-json session with manual permissions.
- `closes` (K11, list since 2026-12-28): the modes in which this provider cannot read, search or change the closed names of `files/service.py` inside `cwd`.
  Now `["work"]` for Claude and `[]` for Codex. Commands in such a folder always ask the person, because a started program can open any file.
  Both providers currently return false. The panel keeps its guard and the runner checks the selected tree
  before launch, refusing closed files and links. It skips Git metadata directories. This preflight cannot
  guarantee isolation from arbitrary shell commands or later changes.
- Start processes with an argument list, never a shell string; the prompt goes through stdin.
- No secrets in events, logs or errors. Each tool signs in with its own login; AETHER stores no keys.

## files

```python
roots() -> [ {"id", "path", "writable": bool} ]
tree(root_id, path="") -> [ {"name", "path", "dir": bool, "size", "modified", "closed": bool} ]
read(root_id, path, limit=200_000) -> {"text", "truncated": bool}
propose(root_id, ops) -> {"plan_id", "ops", "warnings"}     # op: move | rename | delete | mkdir | write
apply(plan_id) -> {"done", "failed"}                        # the app calls this only after the user clicks approve
restore(plan_id, root_id=None) -> {"done", "failed"}        # optional expected origin for panel requests
```

Rules:
- `roots()` lists `aether` first, then the current valid master from `cortex/root.txt`, read on each call.
  Its ID is `master-` plus 16 hex digits from SHA-256 of the normalized absolute path. Treat IDs as opaque.
  Unknown or switched roots cannot receive pending changes. A stale plan reports `stale_plan`.
- Every path is resolved and must stay inside its root (`..`, symlinks and junctions cannot escape).
  Only `aether` reserves its top-level `data/`. A master operation cannot change AETHER or move an ancestor of it.
- Closed files are listed by name only: `.env*`, `.dev.vars*`, databases, keys, `.ai-context/private/`, `BurPro/`.
- Deletes and overwrites return a `trash` path relative to **aether**, regardless of the selected root.
  Read trash metadata and previews with `tree("aether", ...)` and `read("aether", ...)`.
  AETHER keeps `data/trash/<plan_id>/`. Master plans use `data/trash/master/<plan_id>/` and require
  `root.json` with `{"id": str, "path": str, "device": str, "inode": str}`. Use the saved ID to filter
  plans in the panel. Never treat a missing master record as an AETHER plan.
  Both layouts use `<step>.path` (UTF-8 path relative to the origin) and `<step>/<original name>`.
- Pass the selected ID to `restore` in the panel. A missing or changed master, a different directory at the
  saved location or a mismatched selection raises `AetherError("root_changed", ...)`. Restore uses only the
  current validated root, never a path supplied by metadata. An occupied destination reports `exists` in
  `failed` and leaves the backup available for retry. Legacy AETHER plans still support `restore(plan_id)`.
- `propose` changes nothing.
- `write` may keep or drop what looks like a key or password in the file, but not add any (`new_secret`, says the line only).

## app (for reference)
Local server on `127.0.0.1` with a per-start token and Host/Origin checks. It records every run, approval and file
operation in `data/journal.jsonl` (the Audit module).
