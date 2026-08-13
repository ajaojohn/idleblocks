"""Resident overlay daemon: socket + state machine + window."""

from __future__ import annotations

import socket
import threading
import time
from pathlib import Path

from idleblocks.config import load_config, save_config
from idleblocks.ipc import bind_server, read_command, write_reply
from idleblocks.machine import Effects, Machine
from idleblocks.paths import config_path, pid_path, socket_path
from idleblocks.window import Overlay


def now_ms() -> int:
    """Monotonic-ish wall clock in milliseconds."""
    return int(time.time() * 1000)


def run_daemon() -> None:
    """Load config, start the overlay, and serve play/pause commands."""
    cfg_file = config_path()
    config = load_config(cfg_file)
    machine = Machine(config)
    overlay = Overlay(
        config=config,
        config_file=cfg_file,
        on_blur=machine.blur,
        on_focus=machine.focus,
        on_esc=lambda: machine.esc(now_ms()),
        on_close=machine.close,
    )
    state = _DaemonState(machine, overlay, cfg_file)
    pid_path().parent.mkdir(parents=True, exist_ok=True)
    pid_path().write_text(_pid())
    overlay.start(lambda: state.serve())


def _pid() -> str:
    import os

    return str(os.getpid())


class _DaemonState:
    def __init__(self, machine: Machine, overlay: Overlay, cfg_file: Path) -> None:
        self.machine = machine
        self.overlay = overlay
        self.cfg_file = cfg_file
        self._lock = threading.Lock()

    def serve(self) -> None:
        server = bind_server(socket_path())
        ticker = threading.Thread(target=self._tick_loop, daemon=True)
        ticker.start()
        acceptor = threading.Thread(target=self._accept_loop, args=(server,), daemon=True)
        acceptor.start()

    def _accept_loop(self, server: socket.socket) -> None:
        while True:
            try:
                conn, _ignored = server.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                payload = read_command(conn)
                if payload is None:
                    write_reply(conn, {"ok": False, "error": "bad request"})
                    continue
                write_reply(conn, self.handle(payload))

    def _tick_loop(self) -> None:
        while True:
            time.sleep(0.05)
            with self._lock:
                effects = self.machine.tick(now_ms())
            self._apply(effects)

    def handle(self, payload: dict[str, object]) -> dict[str, object]:
        cmd = str(payload.get("cmd", ""))
        conv = str(payload.get("id", ""))
        value = payload.get("value", conv)
        with self._lock:
            effects = self._dispatch(cmd, conv, value)
            if cmd in {"allow", "deny", "off", "on", "set-steal", "set-return"}:
                save_config(self.cfg_file, self.machine.config)
        self._apply(effects)
        return {"ok": True, "visibility": self.machine.visibility.value}

    def _dispatch(self, cmd: str, conv: str, value: object) -> Effects:
        machine = self.machine
        if cmd == "play":
            return machine.play(conv, now_ms())
        if cmd == "pause":
            return machine.pause(conv, now_ms())
        if cmd == "allow":
            machine.allow(conv)
            return Effects()
        if cmd == "deny":
            return machine.deny(conv)
        if cmd == "off":
            return machine.set_master_enabled(False)
        if cmd == "on":
            return machine.set_master_enabled(True)
        if cmd == "session-off":
            return machine.set_session_disabled(True)
        if cmd == "status":
            return Effects()
        if cmd == "reload":
            loaded = load_config(self.cfg_file)
            machine.config = loaded
            return Effects()
        if cmd == "set-steal":
            machine.config.steal_focus_delay_ms = int(str(value))
            return Effects()
        if cmd == "set-return":
            machine.config.return_focus_delay_ms = int(str(value))
            return Effects()
        return Effects()

    def _apply(self, effects: Effects) -> None:
        if (
            not effects.show_and_steal_focus
            and not effects.hide_and_restore_focus
            and not effects.pause_gravity
            and not effects.unpause_gravity
        ):
            return
        self.overlay.apply(effects)
