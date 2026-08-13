"""CLI hook intercept without launching the GUI."""

import io
import json
from pathlib import Path

from idleblocks import __version__
from idleblocks.cli import _ensure_daemon, main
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


def _patch_hook_files(monkeypatch) -> None:
    monkeypatch.setattr("idleblocks.cli.read_json", lambda path: {})
    monkeypatch.setattr("idleblocks.cli.write_json", lambda path, data: None)
    monkeypatch.setattr("idleblocks.cli.merge_cursor_hooks", lambda data, binary: data)
    monkeypatch.setattr("idleblocks.cli.merge_claude_settings", lambda data, binary: data)
    monkeypatch.setattr("idleblocks.cli.merge_codex_hooks", lambda data, binary: data)
    monkeypatch.setattr("idleblocks.cli.strip_cursor_hooks", lambda data, binary: data)
    monkeypatch.setattr("idleblocks.cli.strip_claude_settings", lambda data, binary: data)
    monkeypatch.setattr("idleblocks.cli.strip_codex_hooks", lambda data, binary: data)
    monkeypatch.setattr("idleblocks.cli._binary", lambda: "/opt/bin/idleblocks")


def test_ensure_daemon_skips_when_version_matches(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("IDLEBLOCKS_HOME", str(tmp_path))
    monkeypatch.delenv("IDLEBLOCKS_NO_DAEMON", raising=False)
    spawned: list[object] = []
    monkeypatch.setattr(
        "idleblocks.cli.send_command",
        lambda *args, **kwargs: {"ok": True, "version": __version__},
    )
    monkeypatch.setattr(
        "idleblocks.cli.subprocess.Popen",
        lambda *args, **kwargs: spawned.append(1),
    )
    _ensure_daemon()
    assert spawned == []


def test_ensure_daemon_restarts_on_version_mismatch(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("IDLEBLOCKS_HOME", str(tmp_path))
    monkeypatch.delenv("IDLEBLOCKS_NO_DAEMON", raising=False)
    (tmp_path / "daemon.pid").write_text("99999")
    spawned: list[object] = []
    killed: list[tuple[int, int]] = []

    def fake_send(*args: object, **kwargs: object) -> dict[str, object]:
        if not spawned:
            if not killed:
                return {"ok": True, "version": "9.9.9"}
            raise OSError("stopping")
        return {"ok": True, "version": __version__, "ready": True}

    monkeypatch.setattr("idleblocks.cli.send_command", fake_send)
    monkeypatch.setattr("idleblocks.cli._kill_group", lambda pid, sig: killed.append((pid, sig)))
    monkeypatch.setattr(
        "idleblocks.cli.subprocess.Popen",
        lambda *args, **kwargs: spawned.append(1),
    )
    monkeypatch.setattr("idleblocks.cli.time.sleep", lambda seconds: None)
    _ensure_daemon()
    assert killed
    assert spawned


def test_install_restarts_daemon(monkeypatch) -> None:
    _patch_hook_files(monkeypatch)
    monkeypatch.delenv("IDLEBLOCKS_NO_DAEMON", raising=False)
    stopped: list[int] = []
    spawned: list[int] = []
    monkeypatch.setattr("idleblocks.cli._stop_daemon", lambda: stopped.append(1))
    monkeypatch.setattr("idleblocks.cli._spawn_daemon", lambda: spawned.append(1) or True)
    assert main(["install"]) == 0
    assert stopped
    assert spawned


def test_uninstall_stops_daemon(monkeypatch) -> None:
    _patch_hook_files(monkeypatch)
    monkeypatch.delenv("IDLEBLOCKS_NO_DAEMON", raising=False)
    stopped: list[int] = []
    monkeypatch.setattr("idleblocks.cli._stop_daemon", lambda: stopped.append(1))
    assert main(["uninstall"]) == 0
    assert stopped


def test_install_refuses_corrupt_json(monkeypatch, tmp_path: Path) -> None:
    from idleblocks.install import InvalidHookConfig

    _patch_hook_files(monkeypatch)
    monkeypatch.delenv("IDLEBLOCKS_NO_DAEMON", raising=False)

    def boom(path: Path) -> dict:
        raise InvalidHookConfig(path, "invalid JSON")

    monkeypatch.setattr("idleblocks.cli.read_json", boom)
    written: list[object] = []
    monkeypatch.setattr("idleblocks.cli.write_json", lambda path, data: written.append(path))
    assert main(["install"]) == 1
    assert written == []


def test_kill_group_skips_non_idleblocks(monkeypatch) -> None:
    from idleblocks.cli import _kill_group

    killed: list[str] = []
    monkeypatch.setattr(
        "idleblocks.cli.subprocess.check_output",
        lambda *args, **kwargs: "/bin/zsh\n",
    )
    monkeypatch.setattr("idleblocks.cli.os.killpg", lambda pid, sig: killed.append("pg"))
    monkeypatch.setattr("idleblocks.cli.os.kill", lambda pid, sig: killed.append("k"))
    _kill_group(1, 15)
    assert killed == []


def test_kill_group_uses_killpg_for_session_leader(monkeypatch) -> None:
    from idleblocks.cli import _kill_group

    killed: list[str] = []
    monkeypatch.setattr(
        "idleblocks.cli.subprocess.check_output",
        lambda *args, **kwargs: "python -m idleblocks daemon\n",
    )
    monkeypatch.setattr("idleblocks.cli.os.getpgid", lambda pid: pid)
    monkeypatch.setattr("idleblocks.cli.os.killpg", lambda pid, sig: killed.append("pg"))
    monkeypatch.setattr("idleblocks.cli.os.kill", lambda pid, sig: killed.append("k"))
    _kill_group(42, 15)
    assert killed == ["pg"]
