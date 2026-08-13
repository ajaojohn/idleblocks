"""Merge hook entries without clobbering unrelated hooks."""

import json
from pathlib import Path

import pytest

from idleblocks.install import (
    InvalidHookConfig,
    merge_claude_settings,
    merge_codex_hooks,
    merge_cursor_hooks,
    read_json,
    strip_codex_hooks,
    strip_cursor_hooks,
    write_json,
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


def test_strip_cursor_matches_idleblocks_basename() -> None:
    merged = merge_cursor_hooks({}, "/old/path/idleblocks")
    stripped = strip_cursor_hooks(merged, "/new/path/idleblocks")
    assert "beforeSubmitPrompt" not in stripped["hooks"]


def test_merge_claude_and_codex() -> None:
    claude = merge_claude_settings({}, COMMAND)
    assert "UserPromptSubmit" in claude["hooks"]
    inner = claude["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert inner["type"] == "command"
    codex = merge_codex_hooks({}, COMMAND)
    assert "UserPromptSubmit" in codex["hooks"]
    hook = codex["hooks"]["UserPromptSubmit"][0]["hooks"][0]
    assert hook["type"] == "command"
    assert "hook codex submit" in hook["command"]
    assert "PermissionRequest" in codex["hooks"]


def test_strip_codex_removes_legacy_top_level() -> None:
    existing = {
        "UserPromptSubmit": [{"command": f"{COMMAND} hook codex submit"}],
        "hooks": {},
    }
    stripped = strip_codex_hooks(existing, COMMAND)
    assert "UserPromptSubmit" not in stripped


def test_merge_codex_keeps_foreign_root_hooks() -> None:
    existing = {
        "UserPromptSubmit": [{"type": "command", "command": "/usr/bin/other-hook"}],
    }
    merged = merge_codex_hooks(existing, COMMAND)
    assert "UserPromptSubmit" not in merged
    commands = [
        item["command"]
        for group in merged["hooks"]["UserPromptSubmit"]
        for item in group["hooks"]
    ]
    assert "/usr/bin/other-hook" in commands
    assert any("hook codex submit" in item for item in commands)


def test_strip_does_not_match_notidleblocks() -> None:
    existing = {
        "hooks": {
            "beforeSubmitPrompt": [
                {"command": "/opt/bin/notidleblocks hook cursor submit"},
            ],
        },
    }
    stripped = strip_cursor_hooks(existing, COMMAND)
    assert stripped["hooks"]["beforeSubmitPrompt"][0]["command"].endswith(
        "notidleblocks hook cursor submit"
    )


def test_read_json_rejects_corrupt_file(tmp_path: Path) -> None:
    path = tmp_path / "hooks.json"
    path.write_text("{")
    with pytest.raises(InvalidHookConfig):
        read_json(path)


def test_write_json_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "hooks.json"
    write_json(path, {"hooks": {}})
    assert json.loads(path.read_text()) == {"hooks": {}}
