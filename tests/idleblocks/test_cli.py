"""CLI hook intercept without launching the GUI."""

import io
import json
from pathlib import Path

from idleblocks.cli import main
from idleblocks.config import load_config
from idleblocks.paths import config_path


def test_hook_idleblocks_on_writes_allowlist(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("IDLEBLOCKS_HOME", str(tmp_path))
    monkeypatch.setenv("IDLEBLOCKS_NO_DAEMON", "1")
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO(json.dumps({"conversation_id": "abc", "prompt": "/idleblocks on"})),
    )
    assert main(["hook", "cursor", "submit"]) == 0
    config = load_config(config_path())
    assert "cursor:abc" in config.enabled_conversations


def test_hook_play_without_allowlist_does_not_crash(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("IDLEBLOCKS_HOME", str(tmp_path))
    monkeypatch.setenv("IDLEBLOCKS_NO_DAEMON", "1")
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO(json.dumps({"conversation_id": "abc", "prompt": "hello"})),
    )
    assert main(["hook", "cursor", "submit"]) == 0
