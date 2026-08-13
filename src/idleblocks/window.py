"""pywebview overlay wrapping vendored tetr.js."""

from __future__ import annotations

import logging
from collections.abc import Callable
from importlib.resources import as_file, files
from pathlib import Path
from typing import Any

from idleblocks.config import Config, save_config
from idleblocks.focus import activate_pid, activate_self, frontmost_pid
from idleblocks.machine import Effects
from idleblocks.paths import data_dir

log = logging.getLogger("idleblocks.window")


class OverlayApi:
    """JS bridge methods exposed to the webview."""

    def __init__(self, overlay: Overlay) -> None:
        self._overlay = overlay

    def on_blur(self) -> None:
        self._overlay.handle_blur()

    def on_focus(self) -> None:
        self._overlay.handle_focus()

    def skip_return(self) -> None:
        self._overlay.handle_esc()

    def save_settings(self, raw: str) -> None:
        path = data_dir() / "game_settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw)

    def load_settings(self) -> str:
        path = data_dir() / "game_settings.json"
        if not path.exists():
            return "{}"
        return path.read_text()


class Overlay:
    """Always-on-top tetr.js window driven by Machine effects."""

    def __init__(
        self,
        config: Config,
        config_file: Path,
        on_blur: Callable[[], Effects],
        on_focus: Callable[[], Effects],
        on_esc: Callable[[], Effects],
        on_close: Callable[[], Effects],
    ) -> None:
        self.config = config
        self.config_file = config_file
        self._on_blur = on_blur
        self._on_focus = on_focus
        self._on_esc = on_esc
        self._on_close = on_close
        self._window: Any = None
        self._restore_pid: int | None = None
        self._started = False
        self._pending_show = False

    def start(self, after_start: Callable[[], None]) -> None:
        """Block on the native GUI loop."""
        import webview

        api = OverlayApi(self)
        with as_file(files("idleblocks") / "web") as web_dir:
            index = Path(web_dir) / "index.html"
            created = webview.create_window(
                "Idleblocks",
                url=index.as_uri(),
                width=self.config.window_width,
                height=self.config.window_height,
                x=self.config.window_x,
                y=self.config.window_y,
                on_top=True,
                hidden=True,
                js_api=api,
            )
            if created is None:
                raise RuntimeError("failed to create overlay window")
            self._window = created
            self._window.events.loaded += self._on_loaded
            self._window.events.closing += self._on_closing
            if self._pending_show:
                self._pending_show = False
                self._show()
            webview.start(after_start)

    def apply(self, effects: Effects) -> None:
        """Apply state-machine side effects to the native window."""
        if effects.pause_gravity:
            self._eval("window.__idleblocks && window.__idleblocks.pause()")
        if effects.unpause_gravity:
            self._eval("window.__idleblocks && window.__idleblocks.play()")
        if effects.show_and_steal_focus:
            if self._window is None:
                self._pending_show = True
            else:
                self._show()
        if effects.hide_and_restore_focus:
            self._pending_show = False
            self._hide()

    def handle_blur(self) -> None:
        self._on_blur()

    def handle_focus(self) -> None:
        self._on_focus()

    def handle_esc(self) -> None:
        self._on_esc()

    def _on_loaded(self) -> None:
        self._eval("window.__idleblocks && window.__idleblocks.startEndless()")

    def _on_closing(self) -> bool:
        self._on_close()
        return False

    def window_ready(self) -> bool:
        return self._window is not None

    def hide_native(self) -> None:
        """Hide without evaluate_js. Safe on the Cocoa close path."""
        if self._window is None:
            return
        try:
            self._window.on_top = False
            self._window.hide()
        except Exception:
            log.exception("hide_native failed")

    def _show(self) -> None:
        if self._window is None:
            return
        self._restore_pid = frontmost_pid()
        self._window.on_top = True
        self._window.show()
        activate_self()
        if not self._started:
            self._eval("window.__idleblocks && window.__idleblocks.startEndless()")
            self._started = True
        self._eval("window.__idleblocks && window.__idleblocks.play()")

    def _hide(self) -> None:
        if self._window is None:
            return
        self._eval("window.__idleblocks && window.__idleblocks.pause()")
        self._window.on_top = False
        self._window.hide()
        if self._restore_pid is not None:
            activate_pid(self._restore_pid)
        self._remember_geometry()

    def _eval(self, script: str) -> None:
        if self._window is None:
            return
        try:
            self._window.evaluate_js(script)
        except Exception:
            log.exception("evaluate_js failed")

    def _remember_geometry(self) -> None:
        if self._window is None:
            return
        try:
            self.config.window_x = int(self._window.x)
            self.config.window_y = int(self._window.y)
            self.config.window_width = int(self._window.width)
            self.config.window_height = int(self._window.height)
        except Exception:
            return
        save_config(self.config_file, self.config)
