# Idleblocks Intermission

Idleblocks overlay that plays while a coding agent is working, then pauses and
hides when you need to respond. Works with Cursor, Claude Code, and Codex.

This is a macOS tool. The game is a patched copy of [simonlc/tetr.js](https://github.com/simonlc/tetr.js) (MIT).

## Install

```bash
chmod +x install.sh
./install.sh
```

That puts `idleblocks` on your PATH and merges hook entries into
`~/.cursor/hooks.json`, `~/.claude/settings.json`, and `~/.codex/hooks.json`.
Existing hooks are left alone.

## Use

New chats are off. In a chat, send exactly:

```
/idleblocks on
```

The hook intercepts that message (the model never sees it). The next prompt
in that chat will raise the overlay after 1.5s. Send `/idleblocks off` to opt that
chat out.

```
idleblocks off          # master kill switch
idleblocks on
idleblocks off --session
idleblocks set steal-focus-delay 1500
idleblocks set return-focus-delay 2000
idleblocks uninstall
```

## Develop

```bash
uv sync --group dev
uv run pytest -q
uv run ruff check src tests
uv run ruff format src tests
uv run ty check src tests
```
