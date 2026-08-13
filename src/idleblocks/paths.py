"""Filesystem locations for config, socket, and logs."""

from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    """Return the per-user data directory, overridable for tests."""
    override = os.environ.get("IDLEBLOCKS_HOME")
    if override:
        return Path(override)
    return Path.home() / "Library" / "Application Support" / "idleblocks"


def config_path() -> Path:
    """Path to config.toml."""
    return data_dir() / "config.toml"


def socket_path() -> Path:
    """Path to the daemon Unix socket."""
    return data_dir() / "idleblocks.sock"


def pid_path() -> Path:
    """Path to the daemon pid file."""
    return data_dir() / "daemon.pid"
