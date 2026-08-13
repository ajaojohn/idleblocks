"""Command-line interface for Idleblocks."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from idleblocks import __version__
from idleblocks.config import load_config, save_config
from idleblocks.hooks import Adapter, parse_hook
from idleblocks.install import (
    InvalidHookConfig,
    merge_claude_settings,
    merge_codex_hooks,
    merge_cursor_hooks,
    read_json,
    strip_claude_settings,
    strip_codex_hooks,
    strip_cursor_hooks,
    write_json,
)
from idleblocks.ipc import send_command
from idleblocks.paths import config_path, data_dir, pid_path, socket_path


def main(argv: list[str] | None = None) -> int:
    """Run the idleblocks CLI."""
    parser = _parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 2
    try:
        return int(handler(args))
    except Exception:
        if getattr(args, "fail_open", False):
            return 0
        raise


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="idleblocks")
    sub = parser.add_subparsers(dest="command")

    play = sub.add_parser("play", help="signal that an agent is working")
    play.add_argument("--id", required=True)
    play.set_defaults(handler=_cmd_play, fail_open=True)

    pause = sub.add_parser("pause", help="signal that an agent needs you")
    pause.add_argument("--id", required=True)
    pause.set_defaults(handler=_cmd_pause, fail_open=True)

    allow = sub.add_parser("allow", help="opt a conversation in")
    allow.add_argument("--id", required=True)
    allow.set_defaults(handler=_cmd_allow)

    deny = sub.add_parser("deny", help="opt a conversation out")
    deny.add_argument("--id", required=True)
    deny.set_defaults(handler=_cmd_deny)

    off = sub.add_parser("off", help="master kill switch")
    off.add_argument("--session", action="store_true")
    off.set_defaults(handler=_cmd_off)

    on = sub.add_parser("on", help="re-enable the master switch")
    on.set_defaults(handler=_cmd_on)

    status = sub.add_parser("status", help="show daemon status")
    status.set_defaults(handler=_cmd_status)

    setter = sub.add_parser("set", help="set a delay in milliseconds")
    setter.add_argument(
        "key",
        choices=["steal-focus-delay", "return-focus-delay"],
    )
    setter.add_argument("ms", type=int)
    setter.set_defaults(handler=_cmd_set)

    hook = sub.add_parser("hook", help="run from an agent hook")
    hook.add_argument("adapter", choices=["cursor", "claude", "codex"])
    hook.add_argument("event")
    hook.set_defaults(handler=_cmd_hook, fail_open=True)

    install = sub.add_parser("install", help="merge user-level hook configs")
    install.set_defaults(handler=_cmd_install)

    uninstall = sub.add_parser("uninstall", help="remove hook entries and quit")
    uninstall.set_defaults(handler=_cmd_uninstall)

    daemon = sub.add_parser("daemon", help="run the overlay process")
    daemon.set_defaults(handler=_cmd_daemon)
    return parser


def _cmd_play(args: argparse.Namespace) -> int:
    _ensure_daemon()
    _send({"cmd": "play", "id": args.id}, start=False)
    return 0


def _cmd_pause(args: argparse.Namespace) -> int:
    _send({"cmd": "pause", "id": args.id}, start=False)
    return 0


def _cmd_allow(args: argparse.Namespace) -> int:
    config = load_config(config_path())
    if args.id not in config.enabled_conversations:
        config.enabled_conversations.append(args.id)
        save_config(config_path(), config)
    _ensure_daemon()
    _send({"cmd": "allow", "id": args.id}, start=False)
    return 0


def _cmd_deny(args: argparse.Namespace) -> int:
    config = load_config(config_path())
    config.enabled_conversations = [
        item for item in config.enabled_conversations if item != args.id
    ]
    save_config(config_path(), config)
    _send({"cmd": "deny", "id": args.id}, start=False)
    return 0


def _cmd_off(args: argparse.Namespace) -> int:
    if args.session:
        _send({"cmd": "session-off"}, start=False)
        return 0
    config = load_config(config_path())
    config.enabled = False
    save_config(config_path(), config)
    _send({"cmd": "off"}, start=False)
    return 0


def _cmd_on(args: argparse.Namespace) -> int:
    config = load_config(config_path())
    config.enabled = True
    save_config(config_path(), config)
    _send({"cmd": "on"}, start=False)
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    del args
    reply = _send({"cmd": "status"}, start=False)
    print(reply.get("visibility", "not running"))
    return 0


def _cmd_set(args: argparse.Namespace) -> int:
    config = load_config(config_path())
    if args.key == "steal-focus-delay":
        config.steal_focus_delay_ms = args.ms
        cmd = "set-steal"
    else:
        config.return_focus_delay_ms = args.ms
        cmd = "set-return"
    save_config(config_path(), config)
    _send({"cmd": cmd, "value": args.ms}, start=False)
    return 0


def _cmd_hook(args: argparse.Namespace) -> int:
    raw = sys.stdin.read()
    adapter: Adapter = args.adapter
    event = parse_hook(adapter, args.event, raw)
    if event.action == "ignore":
        return 0
    if event.action == "allow":
        code = _cmd_allow(argparse.Namespace(id=event.conversation_id))
    elif event.action == "deny":
        code = _cmd_deny(argparse.Namespace(id=event.conversation_id))
    elif event.action == "play":
        code = _cmd_play(argparse.Namespace(id=event.conversation_id))
    elif event.action == "pause":
        code = _cmd_pause(argparse.Namespace(id=event.conversation_id))
    else:
        return 0
    if event.stdout and code == 0:
        sys.stdout.write(event.stdout + "\n")
    return code


def _cmd_install(args: argparse.Namespace) -> int:
    del args
    binary = _binary()
    cursor = Path.home() / ".cursor" / "hooks.json"
    claude = Path.home() / ".claude" / "settings.json"
    codex = Path.home() / ".codex" / "hooks.json"
    try:
        cursor_data = read_json(cursor)
        claude_data = read_json(claude)
        codex_data = read_json(codex)
    except InvalidHookConfig as exc:
        print(f"Refusing to install: {exc}", file=sys.stderr)
        return 1
    write_json(cursor, merge_cursor_hooks(cursor_data, binary))
    write_json(claude, merge_claude_settings(claude_data, binary))
    write_json(codex, merge_codex_hooks(codex_data, binary))
    print(f"Installed hooks using {binary}")
    if not _ensure_daemon(restart=True):
        print("Hooks installed, but the overlay daemon did not start.", file=sys.stderr)
        return 1
    return 0


def _cmd_uninstall(args: argparse.Namespace) -> int:
    del args
    binary = _binary()
    _stop_daemon()
    cursor = Path.home() / ".cursor" / "hooks.json"
    claude = Path.home() / ".claude" / "settings.json"
    codex = Path.home() / ".codex" / "hooks.json"
    try:
        cursor_data = read_json(cursor)
        claude_data = read_json(claude)
        codex_data = read_json(codex)
    except InvalidHookConfig as exc:
        print(f"Stopped daemon; hook files unchanged: {exc}", file=sys.stderr)
        return 1
    write_json(cursor, strip_cursor_hooks(cursor_data, binary))
    write_json(claude, strip_claude_settings(claude_data, binary))
    write_json(codex, strip_codex_hooks(codex_data, binary))
    print("Removed Idleblocks hook entries")
    return 0


def _cmd_daemon(args: argparse.Namespace) -> int:
    del args
    from idleblocks.daemon import run_daemon

    run_daemon()
    return 0


def _binary() -> str:
    found = shutil.which("idleblocks")
    if found:
        return found
    return str(Path(sys.argv[0]).resolve())


def _send(payload: dict[str, object], start: bool = True) -> dict[str, object]:
    path = socket_path()
    try:
        return send_command(path, payload)
    except OSError:
        if not start:
            return {"ok": False, "error": "daemon not running"}
        raise


def _daemon_version() -> str | None:
    try:
        reply = send_command(socket_path(), {"cmd": "status"}, timeout=0.4)
    except OSError:
        return None
    found = reply.get("version")
    return str(found) if found is not None else ""


def _kill_group(pid: int, sig: int) -> None:
    try:
        cmd = subprocess.check_output(
            ["ps", "-p", str(pid), "-o", "command="],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return
    if "idleblocks" not in cmd:
        return
    try:
        pgid = os.getpgid(pid)
    except OSError:
        return
    if pgid == pid:
        try:
            os.killpg(pid, sig)
            return
        except OSError:
            pass
    try:
        os.kill(pid, sig)
    except OSError:
        return


def _stop_daemon() -> None:
    if os.environ.get("IDLEBLOCKS_NO_DAEMON"):
        return
    pid_file = pid_path()
    pid: int | None = None
    if pid_file.exists():
        try:
            pid = int(pid_file.read_text().strip())
        except ValueError:
            pid = None
    if pid is not None:
        _kill_group(pid, signal.SIGTERM)
    sock = socket_path()
    if not _wait_until_dead(sock, attempts=20):
        if pid is not None:
            _kill_group(pid, signal.SIGKILL)
        if not _wait_until_dead(sock, attempts=10):
            return
    sock.unlink(missing_ok=True)
    pid_file.unlink(missing_ok=True)


def _wait_until_dead(sock: Path, attempts: int) -> bool:
    for _ in range(attempts):
        try:
            send_command(sock, {"cmd": "status"}, timeout=0.1)
        except TimeoutError:
            time.sleep(0.1)
            continue
        except OSError:
            return True
        time.sleep(0.1)
    return False


def _spawn_daemon() -> bool:
    path = socket_path()
    log_file = data_dir() / "daemon.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    handle = log_file.open("a")
    subprocess.Popen(
        [sys.executable, "-m", "idleblocks", "daemon"],
        start_new_session=True,
        stdout=handle,
        stderr=handle,
    )
    handle.close()
    for _ in range(50):
        try:
            reply = send_command(path, {"cmd": "status"}, timeout=0.2)
            if reply.get("ready"):
                return True
        except OSError:
            time.sleep(0.1)
    print("idleblocks: daemon did not start", file=sys.stderr)
    return False


def _ensure_daemon(*, restart: bool = False) -> bool:
    if os.environ.get("IDLEBLOCKS_NO_DAEMON"):
        return True
    if not restart and _daemon_version() == __version__:
        return True
    _stop_daemon()
    return _spawn_daemon()
