"""Vendored game files must ship in the package."""

from importlib.resources import files


def test_web_bundle_contains_game() -> None:
    web = files("idleblocks") / "web"
    assert (web / "index.html").is_file()
    assert (web / "game.js").is_file()
    assert (web / "bridge.js").is_file()
