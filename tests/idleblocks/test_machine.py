"""State-machine behavior for play/pause delays, refcount, and allowlist."""

from idleblocks.config import Config
from idleblocks.machine import Machine, Visibility


def _allowed(conversation_id: str = "cursor:a") -> Machine:
    return Machine(
        Config(
            enabled=True,
            steal_focus_delay_ms=1500,
            return_focus_delay_ms=2000,
            enabled_conversations=[conversation_id],
        )
    )


def test_play_ignored_when_conversation_not_allowlisted() -> None:
    machine = Machine(Config(enabled=True, enabled_conversations=[]))
    effects = machine.play("cursor:a", now_ms=0)
    assert not effects.show_and_steal_focus
    assert machine.visibility is Visibility.HIDDEN


def test_play_ignored_when_master_disabled() -> None:
    machine = Machine(Config(enabled=False, enabled_conversations=["cursor:a"]))
    effects = machine.play("cursor:a", now_ms=0)
    assert not effects.show_and_steal_focus
    assert machine.visibility is Visibility.HIDDEN


def test_play_starts_steal_delay_and_does_not_show_yet() -> None:
    machine = _allowed()
    effects = machine.play("cursor:a", now_ms=0)
    assert not effects.show_and_steal_focus
    assert machine.visibility is Visibility.STEAL_DELAY


def test_pause_during_steal_delay_never_shows_window() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    effects = machine.pause("cursor:a", now_ms=500)
    assert not effects.show_and_steal_focus
    assert not effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN


def test_tick_after_steal_delay_shows_and_steals_focus() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    effects = machine.tick(now_ms=1500)
    assert effects.show_and_steal_focus
    assert effects.unpause_gravity
    assert machine.visibility is Visibility.PLAYING


def test_zero_steal_delay_shows_immediately() -> None:
    machine = Machine(
        Config(
            steal_focus_delay_ms=0,
            enabled_conversations=["cursor:a"],
        )
    )
    effects = machine.play("cursor:a", now_ms=10)
    assert effects.show_and_steal_focus
    assert machine.visibility is Visibility.PLAYING


def test_pause_while_playing_freezes_gravity_and_starts_return_grace() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    machine.tick(now_ms=1500)
    effects = machine.pause("cursor:a", now_ms=2000)
    assert effects.pause_gravity
    assert not effects.hide_and_restore_focus
    assert machine.visibility is Visibility.RETURN_GRACE


def test_tick_after_return_grace_hides_and_restores_focus() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    machine.tick(now_ms=1500)
    machine.pause("cursor:a", now_ms=2000)
    effects = machine.tick(now_ms=4000)
    assert effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN


def test_zero_return_delay_hides_immediately() -> None:
    machine = Machine(
        Config(
            steal_focus_delay_ms=0,
            return_focus_delay_ms=0,
            enabled_conversations=["cursor:a"],
        )
    )
    machine.play("cursor:a", now_ms=0)
    effects = machine.pause("cursor:a", now_ms=10)
    assert effects.pause_gravity
    assert effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN


def test_play_during_return_grace_cancels_hide_and_resumes() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    machine.tick(now_ms=1500)
    machine.pause("cursor:a", now_ms=2000)
    effects = machine.play("cursor:a", now_ms=2500)
    assert effects.unpause_gravity
    assert not effects.hide_and_restore_focus
    assert machine.visibility is Visibility.PLAYING
    later = machine.tick(now_ms=5000)
    assert not later.hide_and_restore_focus


def test_two_sessions_keep_window_until_both_pause() -> None:
    machine = Machine(
        Config(
            steal_focus_delay_ms=0,
            return_focus_delay_ms=0,
            enabled_conversations=["cursor:a", "claude:b"],
        )
    )
    machine.play("cursor:a", now_ms=0)
    machine.play("claude:b", now_ms=1)
    first = machine.pause("cursor:a", now_ms=2)
    assert not first.hide_and_restore_focus
    assert machine.visibility is Visibility.PLAYING
    second = machine.pause("claude:b", now_ms=3)
    assert second.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN


def test_duplicate_play_from_same_id_is_idempotent() -> None:
    machine = Machine(Config(steal_focus_delay_ms=0, enabled_conversations=["cursor:a"]))
    machine.play("cursor:a", now_ms=0)
    effects = machine.play("cursor:a", now_ms=50)
    assert not effects.show_and_steal_focus
    assert machine.visibility is Visibility.PLAYING


def test_pause_unknown_id_is_noop() -> None:
    machine = _allowed()
    effects = machine.pause("cursor:missing", now_ms=0)
    assert not effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN


def test_play_during_steal_delay_is_idempotent() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    machine.play("cursor:a", now_ms=1000)
    early = machine.tick(now_ms=1500)
    assert early.show_and_steal_focus
    assert machine.visibility is Visibility.PLAYING


def test_blur_pauses_gravity_without_hiding() -> None:
    machine = Machine(Config(steal_focus_delay_ms=0, enabled_conversations=["cursor:a"]))
    machine.play("cursor:a", now_ms=0)
    effects = machine.blur()
    assert effects.pause_gravity
    assert not effects.hide_and_restore_focus
    assert machine.visibility is Visibility.PLAYING


def test_focus_unpauses_gravity_after_blur() -> None:
    machine = Machine(Config(steal_focus_delay_ms=0, enabled_conversations=["cursor:a"]))
    machine.play("cursor:a", now_ms=0)
    machine.blur()
    effects = machine.focus()
    assert effects.unpause_gravity
    assert machine.visibility is Visibility.PLAYING


def test_focus_does_not_unpause_during_return_grace() -> None:
    machine = Machine(
        Config(
            steal_focus_delay_ms=0,
            return_focus_delay_ms=2000,
            enabled_conversations=["cursor:a"],
        )
    )
    machine.play("cursor:a", now_ms=0)
    machine.pause("cursor:a", now_ms=1)
    effects = machine.focus()
    assert not effects.unpause_gravity
    assert machine.visibility is Visibility.RETURN_GRACE


def test_close_hides_but_keeps_waiting_id() -> None:
    machine = Machine(Config(steal_focus_delay_ms=0, enabled_conversations=["cursor:a"]))
    machine.play("cursor:a", now_ms=0)
    effects = machine.close()
    assert effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN
    again = machine.play("cursor:a", now_ms=10)
    assert again.show_and_steal_focus


def test_esc_skips_remaining_return_delay() -> None:
    machine = _allowed()
    machine.play("cursor:a", now_ms=0)
    machine.tick(now_ms=1500)
    machine.pause("cursor:a", now_ms=2000)
    effects = machine.esc(now_ms=2100)
    assert effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN


def test_master_off_hides_immediately_and_skips_grace() -> None:
    machine = Machine(Config(steal_focus_delay_ms=0, enabled_conversations=["cursor:a"]))
    machine.play("cursor:a", now_ms=0)
    effects = machine.set_master_enabled(False)
    assert effects.hide_and_restore_focus
    assert machine.visibility is Visibility.HIDDEN
    assert machine.play("cursor:a", now_ms=1).show_and_steal_focus is False


def test_master_on_clears_session_disabled() -> None:
    machine = _allowed()
    machine.set_session_disabled(True)
    machine.set_master_enabled(True)
    assert machine.session_disabled is False
    machine.play("cursor:a", now_ms=0)
    assert machine.visibility is Visibility.STEAL_DELAY


def test_allow_then_play_starts_delay() -> None:
    machine = Machine(Config(enabled=True, enabled_conversations=[]))
    machine.allow("cursor:a")
    effects = machine.play("cursor:a", now_ms=0)
    assert machine.visibility is Visibility.STEAL_DELAY
    assert not effects.show_and_steal_focus


def test_deny_pauses_that_conversation() -> None:
    machine = Machine(
        Config(
            steal_focus_delay_ms=0,
            return_focus_delay_ms=0,
            enabled_conversations=["cursor:a"],
        )
    )
    machine.play("cursor:a", now_ms=0)
    effects = machine.deny("cursor:a")
    assert effects.hide_and_restore_focus
    assert "cursor:a" not in machine.config.enabled_conversations
