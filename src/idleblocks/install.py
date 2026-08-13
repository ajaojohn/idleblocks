"""Merge and strip user-level hook configs for Cursor, Claude, and Codex."""

from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path
from typing import Any

CursorConfig = dict[str, Any]
_OURS_RE = re.compile(
    r"(?:^|[/'\"\\])idleblocks['\"]?\s+hook\s+(cursor|claude|codex)\b"
)
_CODEX_EVENTS = (
    ("UserPromptSubmit", "submit"),
    ("Stop", "stop"),
    ("PermissionRequest", "permission"),
    ("PostToolUse", "post-tool"),
)


class InvalidHookConfig(Exception):
    """Existing hook/settings file is not a JSON object."""

    def __init__(self, path: Path, detail: str) -> None:
        super().__init__(f"{path}: {detail}")
        self.path = path


def merge_cursor_hooks(existing: CursorConfig, binary: str) -> CursorConfig:
    """Add Idleblocks entries to ~/.cursor/hooks.json."""
    result = dict(existing)
    result["version"] = existing.get("version", 1)
    hooks = dict(existing.get("hooks") or {})
    cmd = _hook_command(binary, "cursor")
    _append_unique(hooks, "beforeSubmitPrompt", {"command": f"{cmd} submit"})
    _append_unique(hooks, "stop", {"command": f"{cmd} stop"})
    _append_unique(
        hooks,
        "preToolUse",
        {"command": f"{cmd} ask", "matcher": "AskQuestion"},
    )
    _append_unique(
        hooks,
        "postToolUse",
        {"command": f"{cmd} post-ask", "matcher": "AskQuestion"},
    )
    result["hooks"] = hooks
    return result


def strip_cursor_hooks(existing: CursorConfig, binary: str) -> CursorConfig:
    """Remove Idleblocks entries from ~/.cursor/hooks.json."""
    result = dict(existing)
    result["hooks"] = _strip_flat(existing.get("hooks") or {}, binary)
    return result


def merge_claude_settings(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Add Idleblocks entries to ~/.claude/settings.json."""
    result = dict(existing)
    hooks = dict(existing.get("hooks") or {})
    cmd = _hook_command(binary, "claude")
    for event, suffix in (
        ("UserPromptSubmit", "submit"),
        ("Stop", "stop"),
        ("PermissionRequest", "permission"),
        ("PostToolUse", "post-tool"),
    ):
        _append_grouped(hooks, event, f"{cmd} {suffix}")
    result["hooks"] = hooks
    return result


def strip_claude_settings(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Remove Idleblocks entries from ~/.claude/settings.json."""
    result = dict(existing)
    result["hooks"] = _strip_grouped(existing.get("hooks") or {}, binary)
    return result


def merge_codex_hooks(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Add Idleblocks entries to ~/.codex/hooks.json."""
    result = dict(existing)
    hooks = dict(existing.get("hooks") or {})
    cmd = _hook_command(binary, "codex")
    for event, suffix in _CODEX_EVENTS:
        legacy = result.pop(event, None)
        if isinstance(legacy, list):
            for item in legacy:
                if isinstance(item, dict) and not _is_ours(item, binary):
                    _append_grouped_entry(hooks, event, item)
        _append_grouped(hooks, event, f"{cmd} {suffix}")
    result["hooks"] = hooks
    return result


def strip_codex_hooks(existing: dict[str, Any], binary: str) -> dict[str, Any]:
    """Remove Idleblocks entries from ~/.codex/hooks.json."""
    result = dict(existing)
    if "hooks" in existing:
        result["hooks"] = _strip_grouped(existing.get("hooks") or {}, binary)
    for event, _suffix in _CODEX_EVENTS:
        entries = result.get(event)
        if not isinstance(entries, list):
            continue
        kept = [item for item in entries if not _is_ours(item, binary)]
        if kept:
            result[event] = kept
        else:
            result.pop(event, None)
    return result


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object. Missing files are {}. Corrupt files raise."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise InvalidHookConfig(path, f"invalid JSON ({exc.msg})") from exc
    if not isinstance(data, dict):
        raise InvalidHookConfig(path, "JSON root must be an object")
    return data


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write pretty JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2) + "\n"
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(payload)
    if path.exists():
        tmp.chmod(path.stat().st_mode)
    os.replace(tmp, path)


def _hook_command(binary: str, adapter: str) -> str:
    return f"{shlex.quote(binary)} hook {adapter}"


def _append_unique(hooks: dict[str, Any], event: str, entry: dict[str, Any]) -> None:
    items = list(hooks.get(event) or [])
    if entry not in items:
        items.append(entry)
    hooks[event] = items


def _append_grouped(hooks: dict[str, Any], event: str, command: str) -> None:
    _append_grouped_entry(hooks, event, {"type": "command", "command": command})


def _append_grouped_entry(hooks: dict[str, Any], event: str, entry: dict[str, Any]) -> None:
    groups = list(hooks.get(event) or [])
    for group in groups:
        if not isinstance(group, dict):
            continue
        inner = group.get("hooks") or []
        if entry in inner:
            return
    groups.append({"hooks": [entry]})
    hooks[event] = groups


def _strip_flat(hooks: dict[str, Any], binary: str) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for event, entries in hooks.items():
        kept = [item for item in entries if not _is_ours(item, binary)]
        if kept:
            cleaned[event] = kept
    return cleaned


def _strip_grouped(hooks: dict[str, Any], binary: str) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for event, entries in hooks.items():
        kept = []
        for group in entries:
            if not isinstance(group, dict):
                kept.append(group)
                continue
            inner = [item for item in group.get("hooks", []) if not _is_ours(item, binary)]
            if inner:
                kept.append({**group, "hooks": inner})
        if kept:
            cleaned[event] = kept
    return cleaned


def _is_ours(entry: dict[str, Any], binary: str) -> bool:
    command = str(entry.get("command", ""))
    if _OURS_RE.search(command):
        return True
    return bool(binary) and command.startswith(binary) and " hook " in command
