# Idleblocks Intermission

Idleblocks overlay that plays while a coding agent is working, then pauses and
hides when you need to respond. Works with Cursor, Claude Code, and Codex.

macOS only. Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.
The game is a patched copy of [simonlc/tetr.js](https://github.com/simonlc/tetr.js) (MIT).

## Install

`~/.local/bin` must be on your PATH (uv puts the `idleblocks` shim there).

```bash
chmod +x install.sh
./install.sh
```

That installs the tool and merges hook entries into `~/.cursor/hooks.json`,
`~/.claude/settings.json`, and `~/.codex/hooks.json`. Existing valid hooks are
left alone. If one of those files exists but is not a JSON object, install
aborts and does not write.

Re-run `./install.sh` after pulling changes; that recycles the daemon.
The install is editable, so keep this clone on disk. `idleblocks uninstall`
removes hook entries and stops the daemon. Then `uv tool uninstall idleblocks`
if you want the shim gone.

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
idleblocks on           # re-enable, including after off --session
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
