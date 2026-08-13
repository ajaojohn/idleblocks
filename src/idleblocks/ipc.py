"""JSON-line Unix socket client/server for daemon commands."""

from __future__ import annotations

import errno
import json
import os
import socket
from pathlib import Path
from typing import Any

BUFFER_SIZE = 65536
MAX_MESSAGE = 65536


class DaemonAlreadyRunning(Exception):
    """Another daemon is already listening on the socket."""


def send_command(path: Path, payload: dict[str, Any], timeout: float = 2.0) -> dict[str, Any]:
    """Send one JSON object and read one JSON reply."""
    raw = json.dumps(payload) + "\n"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(timeout)
        client.connect(os.fspath(path))
        client.sendall(raw.encode())
        data = b""
        while b"\n" not in data:
            if len(data) >= MAX_MESSAGE:
                return {"ok": False, "error": "reply too large"}
            chunk = client.recv(BUFFER_SIZE)
            if not chunk:
                break
            data += chunk
    if not data.strip():
        return {"ok": False, "error": "empty reply"}
    reply = json.loads(data.decode())
    if isinstance(reply, dict):
        return reply
    return {"ok": False, "error": "invalid reply"}


def bind_server(path: Path) -> socket.socket:
    """Create a listening Unix socket, replacing a stale file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        _reclaim_or_raise(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(os.fspath(path))
    except OSError:
        server.close()
        raise
    server.listen(16)
    server.settimeout(0.05)
    return server


def _reclaim_or_raise(path: Path) -> None:
    try:
        send_command(path, {"cmd": "status"}, timeout=0.2)
    except TimeoutError:
        raise DaemonAlreadyRunning from None
    except ConnectionRefusedError:
        path.unlink(missing_ok=True)
        return
    except OSError as exc:
        if exc.errno in {errno.ENOENT, errno.ENOTSOCK, errno.EINVAL, errno.ECONNREFUSED}:
            path.unlink(missing_ok=True)
            return
        raise DaemonAlreadyRunning from exc
    else:
        raise DaemonAlreadyRunning


def read_command(conn: socket.socket, timeout: float = 2.0) -> dict[str, Any] | None:
    """Read one JSON line from an accepted connection."""
    conn.settimeout(timeout)
    data = b""
    while b"\n" not in data:
        if len(data) >= MAX_MESSAGE:
            return None
        try:
            chunk = conn.recv(BUFFER_SIZE)
        except (TimeoutError, OSError):
            return None
        if not chunk:
            break
        data += chunk
    if not data.strip():
        return None
    try:
        payload = json.loads(data.decode())
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def write_reply(conn: socket.socket, payload: dict[str, Any]) -> None:
    """Write one JSON line reply."""
    conn.sendall((json.dumps(payload) + "\n").encode())
