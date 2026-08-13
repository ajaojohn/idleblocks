"""Resident overlay daemon: socket + state machine + window."""

from __future__ import annotations

import errno
import logging
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path

from idleblocks import __version__
from idleblocks.config import load_config, save_config
from idleblocks.ipc import DaemonAlreadyRunning, bind_server, read_command, write_reply
from idleblocks.machine import Effects, Machine
from idleblocks.paths import config_path, data_dir, pid_path, socket_path
from idleblocks.window import Overlay

log = logging.getLogger("idleblocks.daemon")


def now_ms() -> int:
    """Monotonic elapsed time in milliseconds."""
    return int(time.monotonic() * 1000)


def run_daemon() -> None:
    """Load config, start the overlay, and serve play/pause commands."""
    _setup_logging()
    try:
        server = bind_server(socket_path())
    except DaemonAlreadyRunning:
        return
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            return
        raise
    cfg_file = config_path()
    config = load_config(cfg_file)
    machine = Machine(config)
    state = _DaemonState(machine, cfg_file)
    overlay = Overlay(
        config=config,
        config_file=cfg_file,
        on_blur=lambda: state.gui(machine.blur),
        on_focus=lambda: state.gui(machine.focus),
        on_esc=lambda: state.gui(lambda: machine.esc(now_ms())),
        on_close=lambda: state.close_window(),
    )
    state.overlay = overlay
    pid_path().parent.mkdir(parents=True, exist_ok=True)
    pid_path().write_text(_pid())
    state.serve(server)
    overlay.start(lambda: None)


def _setup_logging() -> None:
    path = data_dir() / "daemon.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        force=True,
    )


def _pid() -> str:
    import os

    return str(os.getpid())


class _DaemonState:
    def __init__(self, machine: Machine, cfg_file: Path) -> None:
        self.machine = machine
        self.overlay: Overlay | None = None
        self.cfg_file = cfg_file
        self._lock = threading.Lock()

    def serve(self, server: socket.socket) -> None:
        ticker = threading.Thread(target=self._tick_loop, daemon=True)
        ticker.start()
        acceptor = threading.Thread(target=self._accept_loop, args=(server,), daemon=True)
        acceptor.start()

    def gui(self, fn: Callable[[], Effects]) -> Effects:
        with self._lock:
            effects = fn()
        self._apply(effects)
        return effects

    def close_window(self) -> Effects:
        with self._lock:
            effects = self.machine.close()
        if self.overlay is not None:
            self.overlay.hide_native()
            threading.Thread(
                target=self.overlay.apply,
                args=(Effects(pause_gravity=True),),
                daemon=True,
            ).start()
        return effects

    def _accept_loop(self, server: socket.socket) -> None:
        while True:
            try:
                conn, _ignored = server.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                try:
                    payload = read_command(conn)
                    if payload is None:
                        write_reply(conn, {"ok": False, "error": "bad request"})
                        continue
                    write_reply(conn, self.handle(payload))
                except Exception:
                    log.exception("hook command failed")
                    try:
                        write_reply(conn, {"ok": False, "error": "internal"})
                    except OSError:
                        pass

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
            visibility = self.machine.visibility.value
            ready = self.overlay is not None and self.overlay.window_ready()
        self._apply(effects)
        return {
            "ok": True,
            "visibility": visibility,
            "version": __version__,
            "ready": ready,
        }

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
            machine.config = load_config(self.cfg_file)
            return Effects()
        if cmd == "set-steal":
            machine.config.steal_focus_delay_ms = int(str(value))
            return Effects()
        if cmd == "set-return":
            machine.config.return_focus_delay_ms = int(str(value))
            return Effects()
        return Effects()

    def _apply(self, effects: Effects) -> None:
        if self.overlay is None:
            return
        if (
            not effects.show_and_steal_focus
            and not effects.hide_and_restore_focus
            and not effects.pause_gravity
            and not effects.unpause_gravity
        ):
            return
        self.overlay.apply(effects)
