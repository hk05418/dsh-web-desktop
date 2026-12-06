"""Native notifications for task completion.

The probe reports the per-session running state. When a session that was
running stops running, its task finished — we surface a native notification
with the session's title, so the user is alerted even while the window is
hidden in the tray.

Uses ``QSystemTrayIcon.showMessage`` (reliable across platforms and tray
implementations). ``QNotification`` (Qt 6.4+) is not available in this PySide6
build, so the tray message is the notification surface.
"""
from __future__ import annotations

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QSystemTrayIcon

# How long the tray notification stays visible (ms).
NOTIFY_MS = 5_000


class TaskNotifier:
    """Watches per-session running state and notifies when a task completes."""

    def __init__(self, tray: QSystemTrayIcon, icon: QIcon | None = None) -> None:
        self._tray = tray
        self._icon = icon
        # id -> title of sessions currently running (the baseline for diffing).
        self._running: dict[str, str] = {}
        self._has_baseline = False

    def on_status(self, phase: str, total: int, running: int, message: str) -> None:
        """Reset the baseline when the server is not ready (avoids false notifies
        after a restart, which resets the running set)."""
        if phase != "ok":
            self._running = {}
            self._has_baseline = False

    def on_sessions(self, sessions: list[dict]) -> None:
        """Diff the running set against the baseline; notify on completions."""
        current = {
            s["id"]: s["title"] for s in sessions if s.get("running") and s.get("id")
        }
        if self._has_baseline:
            completed = [
                title for sid, title in self._running.items() if sid not in current
            ]
            for title in completed:
                self._notify(f"会话「{title}」已完成")
        self._running = current
        self._has_baseline = True

    def _notify(self, message: str) -> None:
        # showMessage overloads: (title, message, icon, ms) or (title, message).
        # The icon arg does not accept None, so pick the overload accordingly.
        if self._icon is not None:
            self._tray.showMessage("dsh-desktop", message, self._icon, NOTIFY_MS)
        else:
            self._tray.showMessage("dsh-desktop", message)
