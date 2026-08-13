"""Unix socket bind must not steal a live daemon's listener."""

from pathlib import Path

import pytest

from idleblocks.ipc import DaemonAlreadyRunning, bind_server


def test_bind_server_keeps_live_socket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sock = tmp_path / "idleblocks.sock"
    sock.write_text("placeholder")
    monkeypatch.setattr(
        "idleblocks.ipc.send_command",
        lambda *args, **kwargs: {"ok": True, "version": "0.1.0"},
    )
    with pytest.raises(DaemonAlreadyRunning):
        bind_server(sock)
    assert sock.exists()
    assert sock.read_text() == "placeholder"


def test_bind_server_replaces_stale_socket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sock = tmp_path / "idleblocks.sock"
    sock.write_text("stale")

    def boom(*args: object, **kwargs: object) -> dict[str, object]:
        raise ConnectionRefusedError("down")

    bound: list[str] = []

    class FakeSocket:
        def bind(self, addr: str) -> None:
            bound.append(addr)

        def listen(self, backlog: int) -> None:
            return

        def settimeout(self, timeout: float) -> None:
            return

        def close(self) -> None:
            return

    monkeypatch.setattr("idleblocks.ipc.send_command", boom)
    monkeypatch.setattr("idleblocks.ipc.socket.socket", lambda *args, **kwargs: FakeSocket())
    bind_server(sock)
    assert not sock.exists()
    assert bound == [str(sock)]
