"""Native notifications for task completion.

The probe already polls ``session/list`` and reports the running-session count.
When that count *decreases*, at least one task finished — we surface a native
notification so the user is alerted even while the window is hidden in the tray.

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
    """Watches the probe's running count and notifies on task completion."""

    def __init__(self, tray: QSystemTrayIcon, icon: QIcon | None = None) -> None:
        self._tray = tray
        self._icon = icon
        self._last_running: int | None = None

    def on_probe_status(self, phase: str, total: int, running: int, message: str) -> None:
        """Feed each probe status update; notifies when the running count drops."""
        if phase != "ok":
            # Server not ready / auth / error: reset the baseline so a restart
            # (which resets the running count) does not trigger a false notify.
            self._last_running = None
            return
        if self._last_running is not None and running < self._last_running:
            completed = self._last_running - running
            self._notify(f"{completed} 个任务完成")
        self._last_running = running

    def _notify(self, message: str) -> None:
        # showMessage overloads: (title, message, icon, ms) or (title, message).
        # The icon arg does not accept None, so pick the overload accordingly.
        if self._icon is not None:
            self._tray.showMessage("dsh-desktop", message, self._icon, NOTIFY_MS)
        else:
            self._tray.showMessage("dsh-desktop", message)
