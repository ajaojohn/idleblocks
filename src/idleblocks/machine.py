"""Pure play/pause state machine. No GUI, no sockets."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from idleblocks.config import Config


class Visibility(Enum):
    """What the overlay window should be doing."""

    HIDDEN = "hidden"
    STEAL_DELAY = "steal_delay"
    PLAYING = "playing"
    RETURN_GRACE = "return_grace"


@dataclass(frozen=True)
class Effects:
    """Side effects the daemon should apply after a transition."""

    show_and_steal_focus: bool = False
    hide_and_restore_focus: bool = False
    pause_gravity: bool = False
    unpause_gravity: bool = False


@dataclass
class Machine:
    """Identity-refcount overlay controller.

    Args:
        config: Mutable settings. Allowlist changes are written back by the
            caller after allow/deny.
    """

    config: Config
    session_disabled: bool = False
    waiting: set[str] = field(default_factory=set)
    visibility: Visibility = Visibility.HIDDEN
    steal_deadline_ms: int | None = None
    return_deadline_ms: int | None = None
    gravity_paused: bool = True
    blur_paused: bool = False

    def play(self, conversation_id: str, now_ms: int) -> Effects:
        """Record that this conversation is waiting on the agent."""
        if self.session_disabled or not self.config.is_allowed(conversation_id):
            return Effects()
        self.waiting.add(conversation_id)
        if self.visibility is Visibility.RETURN_GRACE:
            return self._resume_from_grace()
        if self.visibility is Visibility.PLAYING:
            return Effects()
        if self.visibility is Visibility.STEAL_DELAY:
            self.steal_deadline_ms = now_ms + self.config.steal_focus_delay_ms
            return Effects()
        return self._begin_show(now_ms)

    def pause(self, conversation_id: str, now_ms: int) -> Effects:
        """Record that this conversation no longer needs the overlay."""
        if conversation_id not in self.waiting:
            return Effects()
        self.waiting.discard(conversation_id)
        if self.waiting:
            return Effects()
        return self._begin_hide(now_ms)

    def tick(self, now_ms: int) -> Effects:
        """Advance delay timers. Call from the daemon loop."""
        if (
            self.visibility is Visibility.STEAL_DELAY
            and self.steal_deadline_ms is not None
            and now_ms >= self.steal_deadline_ms
        ):
            return self._enter_playing()
        if (
            self.visibility is Visibility.RETURN_GRACE
            and self.return_deadline_ms is not None
            and now_ms >= self.return_deadline_ms
        ):
            return self._enter_hidden(restore=True)
        return Effects()

    def blur(self) -> Effects:
        """User focused away. Pause gravity; do not hide."""
        if self.visibility is not Visibility.PLAYING:
            return Effects()
        self.blur_paused = True
        self.gravity_paused = True
        return Effects(pause_gravity=True)

    def focus(self) -> Effects:
        """User focused the overlay. Resume only if the agent is still waiting."""
        if self.visibility is not Visibility.PLAYING:
            return Effects()
        self.blur_paused = False
        if self.gravity_paused:
            self.gravity_paused = False
            return Effects(unpause_gravity=True)
        return Effects()

    def close(self) -> Effects:
        """Close/X: hide now, keep waiting ids so the next play can show."""
        if self.visibility is Visibility.HIDDEN:
            return Effects()
        return self._enter_hidden(restore=True)

    def esc(self, now_ms: int) -> Effects:
        """Skip remaining return-focus delay. Ignored outside grace."""
        del now_ms
        if self.visibility is not Visibility.RETURN_GRACE:
            return Effects()
        return self._enter_hidden(restore=True)

    def set_master_enabled(self, enabled: bool) -> Effects:
        """Flip the global kill switch. Off hides immediately."""
        self.config.enabled = enabled
        if enabled:
            return Effects()
        self.waiting.clear()
        if self.visibility is Visibility.HIDDEN:
            return Effects()
        return self._enter_hidden(restore=True)

    def set_session_disabled(self, disabled: bool) -> Effects:
        """In-memory master off until the daemon exits."""
        self.session_disabled = disabled
        if not disabled:
            return Effects()
        self.waiting.clear()
        if self.visibility is Visibility.HIDDEN:
            return Effects()
        return self._enter_hidden(restore=True)

    def allow(self, conversation_id: str) -> None:
        """Opt this conversation in."""
        if conversation_id not in self.config.enabled_conversations:
            self.config.enabled_conversations.append(conversation_id)

    def deny(self, conversation_id: str) -> Effects:
        """Opt this conversation out and drop it from the waiting set."""
        self.config.enabled_conversations = [
            item for item in self.config.enabled_conversations if item != conversation_id
        ]
        return self.pause(conversation_id, now_ms=0)

    def _begin_show(self, now_ms: int) -> Effects:
        delay = self.config.steal_focus_delay_ms
        if delay <= 0:
            return self._enter_playing()
        self.visibility = Visibility.STEAL_DELAY
        self.steal_deadline_ms = now_ms + delay
        return Effects()

    def _begin_hide(self, now_ms: int) -> Effects:
        if self.visibility is Visibility.HIDDEN:
            return Effects()
        if self.visibility is Visibility.STEAL_DELAY:
            self.visibility = Visibility.HIDDEN
            self.steal_deadline_ms = None
            return Effects()
        self.gravity_paused = True
        delay = self.config.return_focus_delay_ms
        if delay <= 0 or self.visibility is not Visibility.PLAYING:
            hidden = self._enter_hidden(restore=True)
            return Effects(
                hide_and_restore_focus=hidden.hide_and_restore_focus,
                pause_gravity=True,
            )
        self.visibility = Visibility.RETURN_GRACE
        self.return_deadline_ms = now_ms + delay
        self.steal_deadline_ms = None
        return Effects(pause_gravity=True)

    def _resume_from_grace(self) -> Effects:
        self.visibility = Visibility.PLAYING
        self.return_deadline_ms = None
        self.gravity_paused = False
        self.blur_paused = False
        return Effects(unpause_gravity=True)

    def _enter_playing(self) -> Effects:
        self.visibility = Visibility.PLAYING
        self.steal_deadline_ms = None
        self.return_deadline_ms = None
        self.gravity_paused = False
        self.blur_paused = False
        return Effects(show_and_steal_focus=True, unpause_gravity=True)

    def _enter_hidden(self, restore: bool) -> Effects:
        was_visible = self.visibility is not Visibility.HIDDEN
        self.visibility = Visibility.HIDDEN
        self.steal_deadline_ms = None
        self.return_deadline_ms = None
        self.gravity_paused = True
        self.blur_paused = False
        return Effects(
            hide_and_restore_focus=restore and was_visible,
            pause_gravity=True,
        )
