"""Hook payload parsing for /idleblocks on|off and play/pause mapping."""

import json

from idleblocks.hooks import parse_hook


def test_cursor_submit_play_uses_conversation_id() -> None:
    event = parse_hook(
        "cursor",
        "submit",
        json.dumps({"conversation_id": "abc", "prompt": "fix the bug"}),
    )
    assert event.action == "play"
    assert event.conversation_id == "cursor:abc"
    assert event.stdout == ""


def test_cursor_idleblocks_on_blocks_prompt() -> None:
    event = parse_hook(
        "cursor",
        "submit",
        json.dumps({"conversation_id": "abc", "prompt": "/idleblocks on"}),
    )
    assert event.action == "allow"
    body = json.loads(event.stdout)
    assert body["continue"] is False
    assert "Idleblocks on" in body["user_message"]


def test_cursor_idleblocks_off_blocks_prompt() -> None:
    event = parse_hook(
        "cursor",
        "submit",
        json.dumps({"conversation_id": "abc", "prompt": "  /idleblocks off  "}),
    )
    assert event.action == "deny"
    body = json.loads(event.stdout)
    assert body["continue"] is False


def test_claude_submit_uses_session_id() -> None:
    event = parse_hook(
        "claude",
        "submit",
        json.dumps({"session_id": "s1", "prompt": "hello"}),
    )
    assert event.conversation_id == "claude:s1"
    assert event.action == "play"


def test_codex_idleblocks_on_uses_block_decision() -> None:
    event = parse_hook(
        "codex",
        "submit",
        json.dumps({"session_id": "t1", "prompt": "/idleblocks on"}),
    )
    assert event.action == "allow"
    body = json.loads(event.stdout)
    assert body["decision"] == "block"


def test_stop_pauses() -> None:
    event = parse_hook("cursor", "stop", json.dumps({"conversation_id": "abc"}))
    assert event.action == "pause"


def test_permission_pauses() -> None:
    event = parse_hook("claude", "permission", json.dumps({"session_id": "s1"}))
    assert event.action == "pause"


def test_post_tool_plays() -> None:
    event = parse_hook("codex", "post-tool", json.dumps({"session_id": "t1"}))
    assert event.action == "play"


def test_ask_pauses_and_post_ask_plays() -> None:
    pause = parse_hook("cursor", "ask", json.dumps({"conversation_id": "abc"}))
    play = parse_hook("cursor", "post-ask", json.dumps({"conversation_id": "abc"}))
    assert pause.action == "pause"
    assert play.action == "play"


def test_invalid_json_is_ignore() -> None:
    event = parse_hook("cursor", "submit", "not-json")
    assert event.action == "ignore"


def test_missing_conversation_id_is_ignore() -> None:
    event = parse_hook("cursor", "submit", json.dumps({"prompt": "hello"}))
    assert event.action == "ignore"
