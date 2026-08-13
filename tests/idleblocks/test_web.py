"""Vendored game files must ship in the package."""

from importlib.resources import files


def test_web_bundle_contains_game() -> None:
    web = files("idleblocks") / "web"
    assert (web / "index.html").is_file()
    assert (web / "game.js").is_file()
    assert (web / "bridge.js").is_file()


def test_guideline_binds_and_endless_hides_menu() -> None:
    game = (files("idleblocks") / "web" / "game.js").read_text()
    assert "rotRight: 38" in game
    assert "holdPiece: 16" in game
    assert "rot180: 65" in game
    assert "if (gametype !== 4) {\n    menu();" not in game
    assert "\n  menu();\n" in game
    assert "gravityUnit * 8" in game
    preview = (files("idleblocks") / "web" / "preview.js").read_text()
    assert "[3, 4, 6]" not in preview
    piece = (files("idleblocks") / "web" / "piece.js").read_text()
    assert "if (gametype !== 4) {\n      menu(3);" in piece


def test_arr_walks_at_sixty_hz() -> None:
    game = (files("idleblocks") / "web" / "game.js").read_text()
    assert "  ARR: 1,\n" in game
    assert "now - lastTickTime < 1000 / 60" in game
    menu = (files("idleblocks") / "web" / "menu.js").read_text()
    assert "if (settings.ARR === 0) {\n    settings.ARR = 1;" in menu
    bridge = (files("idleblocks") / "web" / "bridge.js").read_text()
    assert "if (settings.ARR === 0) {\n      settings.ARR = 1;" in bridge
