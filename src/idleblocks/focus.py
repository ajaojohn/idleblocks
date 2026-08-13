"""macOS focus steal and restore."""

from __future__ import annotations

from typing import Any


def frontmost_pid() -> int | None:
    """Return the pid of the frontmost app, or None if unavailable."""
    try:
        import AppKit
    except ImportError:
        return None
    workspace = getattr(AppKit, "NSWorkspace", None)
    if workspace is None:
        return None
    app = workspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None
    return int(app.processIdentifier())


def activate_pid(pid: int) -> None:
    """Bring the given process's application to the foreground."""
    try:
        import AppKit
    except ImportError:
        return
    running = getattr(AppKit, "NSRunningApplication", None)
    flag = getattr(AppKit, "NSApplicationActivateIgnoringOtherApps", 1)
    if running is None:
        return
    app: Any = running.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        return
    app.activateWithOptions_(flag)


def activate_self() -> None:
    """Bring this process's application to the foreground."""
    try:
        import AppKit
    except ImportError:
        return
    application = getattr(AppKit, "NSApplication", None)
    if application is None:
        return
    application.sharedApplication().activateIgnoringOtherApps_(True)
