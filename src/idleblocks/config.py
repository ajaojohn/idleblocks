"""Persistent config for the Idleblocks overlay daemon."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

DEFAULT_STEAL_FOCUS_DELAY_MS = 1500
DEFAULT_RETURN_FOCUS_DELAY_MS = 2000


@dataclass
class Config:
    """User-editable overlay settings stored in config.toml."""

    enabled: bool = True
    steal_focus_delay_ms: int = DEFAULT_STEAL_FOCUS_DELAY_MS
    return_focus_delay_ms: int = DEFAULT_RETURN_FOCUS_DELAY_MS
    enabled_conversations: list[str] = field(default_factory=list)
    window_x: int | None = None
    window_y: int | None = None
    window_width: int = 480
    window_height: int = 640

    def is_allowed(self, conversation_id: str) -> bool:
        """Return True if this conversation may steal focus."""
        return self.enabled and conversation_id in self.enabled_conversations

    def to_toml(self) -> dict[str, Any]:
        """Serialize to a TOML-compatible dict."""
        data: dict[str, Any] = {
            "enabled": self.enabled,
            "steal_focus_delay_ms": self.steal_focus_delay_ms,
            "return_focus_delay_ms": self.return_focus_delay_ms,
            "enabled_conversations": list(self.enabled_conversations),
            "window_width": self.window_width,
            "window_height": self.window_height,
        }
        if self.window_x is not None:
            data["window_x"] = self.window_x
        if self.window_y is not None:
            data["window_y"] = self.window_y
        return data

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> Config:
        """Build a Config from parsed TOML."""
        conversations = data.get("enabled_conversations", [])
        if not isinstance(conversations, list):
            conversations = []
        return cls(
            enabled=bool(data.get("enabled", True)),
            steal_focus_delay_ms=int(
                data.get("steal_focus_delay_ms", DEFAULT_STEAL_FOCUS_DELAY_MS)
            ),
            return_focus_delay_ms=int(
                data.get("return_focus_delay_ms", DEFAULT_RETURN_FOCUS_DELAY_MS)
            ),
            enabled_conversations=[str(item) for item in conversations],
            window_x=_optional_int(data.get("window_x")),
            window_y=_optional_int(data.get("window_y")),
            window_width=int(data.get("window_width", 480)),
            window_height=int(data.get("window_height", 640)),
        )


def load_config(path: Path) -> Config:
    """Read config.toml, or return defaults if the file is missing."""
    if not path.exists():
        return Config()
    with path.open("rb") as handle:
        return Config.from_mapping(tomllib.load(handle))


def save_config(path: Path, config: Config) -> None:
    """Atomically write config.toml."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with tmp.open("wb") as handle:
        tomli_w.dump(config.to_toml(), handle)
        handle.flush()
        os.fsync(handle.fileno())
    if path.exists():
        tmp.chmod(path.stat().st_mode)
    os.replace(tmp, path)


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)
