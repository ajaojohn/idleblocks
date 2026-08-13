"""Merge and strip user-level hook configs for Cursor, Claude, and Codex."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CursorConfig = dict[str, Any]


def merge_cursor_hooks(existing: CursorConfig, binary: str) -> CursorConfig:
    """Add Idleblocks entries to ~/.cursor/hooks.json."""
    result = dict(existing)
    result["version"] = existing.get("version", 1)
    hooks = dict(existing.get("hooks") or {})
    _append_unique(
        hooks,
        "beforeSubmitPrompt",
        {"command": f"{binary} hook cursor submit"},
    )
    _append_unique(hooks, "stop", {"command": f"{binary} hook cursor stop"})
    _append_unique(
        hooks,
        "preToolUse",
        {"command": f"{binary} hook cursor ask", "matcher": "AskQuestion"},
    )
    _append_unique(
        hooks,
        "postToolUse",
        {"command": f"{binary} hook cursor post-ask", "matcher": "AskQuestion"},
    )
    result["hooks"] = hooks
    return result


def strip_cursor_hooks(existing: CursorConfig, binary: str) -> CursorConfig:
    """Remove Idleblocks entries from ~/.cursor/hooks.json."""
    result = dict(existing)
    hooks = dict(existing.get("hooks") or {})
    cleaned: dict[str, Any] = {}
    for event, entries in hooks.items():
        kept = [item for item in entries if not _is_ours(item, binary)]
        if kept:
            cleaned[event] = kept
    result["hooks"] = cleaned
    return result


def merge_claude_settings(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Add Idleblocks entries to ~/.claude/settings.json."""
    result = dict(existing)
    hooks = dict(existing.get("hooks") or {})
    for event, suffix in (
        ("UserPromptSubmit", "submit"),
        ("Stop", "stop"),
        ("PermissionRequest", "permission"),
        ("PostToolUse", "post-tool"),
    ):
        _append_claude(hooks, event, f"{binary} hook claude {suffix}")
    result["hooks"] = hooks
    return result


def strip_claude_settings(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Remove Idleblocks entries from ~/.claude/settings.json."""
    result = dict(existing)
    hooks = dict(existing.get("hooks") or {})
    cleaned: dict[str, Any] = {}
    for event, entries in hooks.items():
        kept = []
        for group in entries:
            inner = [item for item in group.get("hooks", []) if not _is_ours(item, binary)]
            if inner:
                kept.append({**group, "hooks": inner})
        if kept:
            cleaned[event] = kept
    result["hooks"] = cleaned
    return result


def merge_codex_hooks(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Add Idleblocks entries to ~/.codex/hooks.json."""
    result = dict(existing)
    for event, suffix in (
        ("UserPromptSubmit", "submit"),
        ("Stop", "stop"),
        ("PermissionRequest", "permission"),
        ("PostToolUse", "post-tool"),
    ):
        _append_unique(result, event, {"command": f"{binary} hook codex {suffix}"})
    return result


def strip_codex_hooks(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Remove Idleblocks entries from ~/.codex/hooks.json."""
    result: dict[str, Any] = {}
    for event, entries in existing.items():
        if not isinstance(entries, list):
            result[event] = entries
            continue
        kept = [item for item in entries if not _is_ours(item, binary)]
        if kept:
            result[event] = kept
    return result


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object, or {} if missing/invalid."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write pretty JSON, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _append_unique(hooks: dict[str, Any], event: str, entry: dict[str, Any]) -> None:
    items = list(hooks.get(event) or [])
    if entry not in items:
        items.append(entry)
    hooks[event] = items


def _append_claude(hooks: dict[str, Any], event: str, command: str) -> None:
    groups = list(hooks.get(event) or [])
    entry = {"type": "command", "command": command}
    for group in groups:
        inner = group.get("hooks") or []
        if entry in inner:
            return
    groups.append({"hooks": [entry]})
    hooks[event] = groups


def _is_ours(entry: dict[str, Any], binary: str) -> bool:
    command = str(entry.get("command", ""))
    return command.startswith(binary) and " hook " in command
