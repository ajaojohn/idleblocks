"""Merge hook entries without clobbering unrelated hooks."""

from idleblocks.install import (
    merge_claude_settings,
    merge_codex_hooks,
    merge_cursor_hooks,
    strip_cursor_hooks,
)

COMMAND = "/opt/bin/idleblocks"


def test_merge_cursor_adds_required_events() -> None:
    result = merge_cursor_hooks({}, COMMAND)
    hooks = result["hooks"]
    assert result["version"] == 1
    assert any("hook cursor submit" in item["command"] for item in hooks["beforeSubmitPrompt"])
    assert any("hook cursor stop" in item["command"] for item in hooks["stop"])
    ask = hooks["preToolUse"][0]
    assert ask["matcher"] == "AskQuestion"
    assert "hook cursor ask" in ask["command"]


def test_merge_cursor_preserves_existing_unrelated_hook() -> None:
    existing = {
        "version": 1,
        "hooks": {
            "afterFileEdit": [{"command": "./format.sh"}],
        },
    }
    result = merge_cursor_hooks(existing, COMMAND)
    assert result["hooks"]["afterFileEdit"] == [{"command": "./format.sh"}]


def test_merge_cursor_is_idempotent() -> None:
    once = merge_cursor_hooks({}, COMMAND)
    twice = merge_cursor_hooks(once, COMMAND)
    assert twice == once


def test_strip_cursor_removes_only_ours() -> None:
    merged = merge_cursor_hooks(
        {"hooks": {"afterFileEdit": [{"command": "./format.sh"}]}},
        COMMAND,
    )
    stripped = strip_cursor_hooks(merged, COMMAND)
    assert stripped["hooks"]["afterFileEdit"] == [{"command": "./format.sh"}]
    assert "beforeSubmitPrompt" not in stripped["hooks"]


def test_merge_claude_and_codex() -> None:
    claude = merge_claude_settings({}, COMMAND)
    assert "UserPromptSubmit" in claude["hooks"]
    codex = merge_codex_hooks({}, COMMAND)
    assert "UserPromptSubmit" in codex
    assert "PermissionRequest" in codex
