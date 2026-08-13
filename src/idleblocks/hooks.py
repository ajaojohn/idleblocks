"""Parse agent hook payloads and /idleblocks on|off intercepts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

Adapter = Literal["cursor", "claude", "codex"]
IDLEBLOCKS_ON = "/idleblocks on"
IDLEBLOCKS_OFF = "/idleblocks off"


@dataclass(frozen=True)
class HookEvent:
    """Normalized hook input from Cursor, Claude Code, or Codex."""

    adapter: Adapter
    action: Literal["play", "pause", "allow", "deny", "ignore"]
    conversation_id: str
    stdout: str = ""


def conversation_key(adapter: Adapter, payload: dict[str, Any]) -> str | None:
    """Build the identity-refcount key for this hook payload."""
    raw = (
        payload.get("conversation_id")
        or payload.get("session_id")
        or payload.get("thread_id")
    )
    if raw is None or str(raw).strip() == "":
        return None
    return f"{adapter}:{raw}"


def prompt_text(payload: dict[str, Any]) -> str:
    """Extract the user prompt, if present."""
    prompt = payload.get("prompt") or payload.get("content") or ""
    if isinstance(prompt, str):
        return prompt.strip()
    return ""


def parse_hook(adapter: Adapter, event: str, raw: str) -> HookEvent:
    """Interpret stdin JSON from a hook process.

    Args:
        adapter: Which agent fired the hook.
        event: Short event name (submit, stop, permission, post-tool, ask).
        raw: Raw stdin. Invalid JSON becomes an ignore event.
    """
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return HookEvent(adapter, "ignore", f"{adapter}:invalid")
    if not isinstance(payload, dict):
        return HookEvent(adapter, "ignore", f"{adapter}:invalid")
    conv = conversation_key(adapter, payload)
    if conv is None:
        return HookEvent(adapter, "ignore", f"{adapter}:invalid")
    if event == "submit":
        return _parse_submit(adapter, conv, payload)
    if event in {"stop", "permission", "ask"}:
        return HookEvent(adapter, "pause", conv)
    if event in {"post-tool", "post-ask"}:
        return HookEvent(adapter, "play", conv)
    return HookEvent(adapter, "ignore", conv)


def _parse_submit(adapter: Adapter, conv: str, payload: dict[str, Any]) -> HookEvent:
    text = prompt_text(payload)
    if text == IDLEBLOCKS_ON:
        return HookEvent(adapter, "allow", conv, stdout=_block_stdout(adapter, on=True))
    if text == IDLEBLOCKS_OFF:
        return HookEvent(adapter, "deny", conv, stdout=_block_stdout(adapter, on=False))
    return HookEvent(adapter, "play", conv)


def _block_stdout(adapter: Adapter, on: bool) -> str:
    message = "Idleblocks on for this chat." if on else "Idleblocks off for this chat."
    if adapter == "cursor":
        return json.dumps({"continue": False, "user_message": message})
    if adapter == "codex":
        return json.dumps({"decision": "block", "reason": message})
    return json.dumps(
        {
            "continue": False,
            "decision": "block",
            "reason": message,
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": message,
            },
        }
    )
