"""Config load/save round-trip."""

from pathlib import Path

from idleblocks.config import Config, load_config, save_config


def test_missing_file_returns_defaults(tmp_path: Path) -> None:
    config = load_config(tmp_path / "config.toml")
    assert config.enabled is True
    assert config.steal_focus_delay_ms == 1500
    assert config.return_focus_delay_ms == 2000
    assert config.enabled_conversations == []


def test_save_defaults_omits_null_window_position(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    save_config(path, Config())
    loaded = load_config(path)
    assert loaded.window_x is None
    assert loaded.steal_focus_delay_ms == 1500


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    original = Config(
        enabled=False,
        steal_focus_delay_ms=100,
        return_focus_delay_ms=50,
        enabled_conversations=["cursor:a"],
        window_x=10,
        window_y=20,
    )
    save_config(path, original)
    loaded = load_config(path)
    assert loaded.enabled is False
    assert loaded.steal_focus_delay_ms == 100
    assert loaded.return_focus_delay_ms == 50
    assert loaded.enabled_conversations == ["cursor:a"]
    assert loaded.window_x == 10
    assert loaded.window_y == 20
