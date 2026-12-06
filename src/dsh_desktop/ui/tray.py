"""System tray: server state dot, show/hide, server actions, quit."""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ..config import Config, find_app_icon
from ..server.manager import ServerManager, ServerState

_STATE_COLORS = {
    ServerState.STOPPED: "#8a8f98",
    ServerState.STARTING: "#e6a23c",
    ServerState.READY: "#67c23a",
    ServerState.CRASHED: "#f56c6c",
    ServerState.FAILED: "#f56c6c",
}
_STATE_TEXT = {
    ServerState.STOPPED: "服务器已停止",
    ServerState.STARTING: "服务器启动中…",
    ServerState.READY: "服务器运行中",
    ServerState.CRASHED: "服务器崩溃（等待自动重启）",
    ServerState.FAILED: "服务器启动失败",
}


def _dot_icon(color: str, base: QPixmap | None = None) -> QIcon:
    """Tray icon: optional base (whale logo) + a status dot in the corner."""
    size = 22
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if base is not None and not base.isNull():
        painter.drawPixmap(0, 0, size, size, base)
    # Status dot (bottom-right), with a white border for visibility on any base.
    dot = 9
    x = size - dot - 1
    y = size - dot - 1
    painter.setPen(QColor("white"))
    painter.setBrush(QColor(color))
    painter.drawEllipse(x, y, dot, dot)
    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    """Owns the QSystemTrayIcon; window/server actions are wired by the caller."""

    show_window = Signal()
    stop_server = Signal()
    start_server = Signal()
    open_log = Signal()
    quit_app = Signal()

    def __init__(self, config: Config, server: ServerManager, probe=None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._available = QSystemTrayIcon.isSystemTrayAvailable()
        self._tray = QSystemTrayIcon(self)
        self._tray.setToolTip("dsh-desktop")
        # Base icon (whale logo) for the tray; None falls back to a plain dot.
        self._base: QPixmap | None = None
        icon_path = find_app_icon()
        if icon_path is not None:
            self._base = QPixmap(str(icon_path))
        self._menu = QMenu()
        # NOTE: pass a callable (not a Signal) to addAction — PySide6 6.12 rejects
        # a Signal as the slot ("native Qt signal instance is not callable").
        # Use explicit .triggered.connect() instead.
        self._act_show = self._menu.addAction("显示窗口")
        self._act_show.triggered.connect(self.show_window)
        # Sessions are inserted directly in the main menu (NOT a submenu) between
        # this marker separator and the server actions. Some SNI trays (e.g. CWM)
        # do not support submenus, so a submenu's items would be unclickable.
        self._sessions_sep = self._menu.addSeparator()
        self._session_actions: list = []
        self._session_signature: tuple = ()
        self._act_start = self._menu.addAction("启动服务器")
        self._act_start.triggered.connect(self.start_server)
        self._act_stop = self._menu.addAction("停止服务器")
        self._act_stop.triggered.connect(self.stop_server)
        self._act_log = self._menu.addAction("服务器日志")
        self._act_log.triggered.connect(self.open_log)
        self._menu.addSeparator()
        self._act_quit = self._menu.addAction("退出")
        self._act_quit.triggered.connect(self.quit_app)
        # Context menu on ALL platforms:
        # - Windows: the native tray menu triggers Qt actions.
        # - Linux (SNI/StatusNotifierItem): setContextMenu() publishes the menu
        #   via the `Menu` D-Bus property (com.canonical.dbusmenu). DEs like
        #   Clarion read that property on right-click and render the menu,
        #   calling back via dbusmenu `Event(clicked)` to fire the Qt actions.
        #   Without it the `Menu` property is absent and the DE shows "no menu".
        # The Context-activation fallback below still covers trays that fire
        # Context without rendering the native menu.
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        server.state_changed.connect(self._on_state)
        self._on_state(server.state)
        if probe is not None:
            probe.sessions.connect(self._on_sessions)
        if self._available:
            self._tray.show()
        else:
            # No system tray (some minimal Linux DEs): the icon would be
            # invisible and the app could be orphaned by closing the window.
            # MainWindow.closeEvent checks availability and quits for real.
            server.log_line.emit("警告：系统托盘不可用，关闭窗口将直接退出应用")

    @property
    def available(self) -> bool:
        return self._available

    @property
    def tray_icon(self) -> QSystemTrayIcon:
        """The underlying QSystemTrayIcon (for notifications, etc.)."""
        return self._tray

    def _on_state(self, state: str) -> None:
        color = _STATE_COLORS.get(state, "#8a8f98")
        self._tray.setIcon(_dot_icon(color, self._base))
        self._tray.setToolTip(f"dsh-desktop — {_STATE_TEXT.get(state, state)}")
        running = state in (ServerState.READY, ServerState.STARTING)
        self._act_start.setEnabled(not running)
        self._act_stop.setEnabled(running or state in (ServerState.CRASHED, ServerState.FAILED))

    def _on_sessions(self, sessions: list[dict]) -> None:
        """Insert session items directly into the main menu (no submenu).

        Some SNI trays (e.g. CWM) do not support submenus, so a submenu's items
        would be unclickable. We insert the top sessions between the marker
        separator and the server actions instead.

        IMPORTANT: only rebuild the items when the session list actually changes.
        SNI menus are snapshot-based — recreating the QActions changes their
        D-Bus ids, so a click on a stale id (from a snapshot taken before the
        rebuild) matches nothing and does nothing. Keeping the actions stable
        while the list is unchanged keeps the ids valid.
        """
        top = sessions[:5]
        signature = tuple(
            (s.get("id"), s.get("title"), bool(s.get("running"))) for s in top
        )
        if signature == self._session_signature:
            return  # unchanged: keep the existing actions (stable ids)
        self._session_signature = signature

        # Remove the previous session actions.
        for act in self._session_actions:
            self._menu.removeAction(act)
        self._session_actions = []

        if not top:
            return

        # Insert the top 5 sessions (most-recent first) after the marker separator.
        for s in top:
            title = s.get("title", "会话")
            label = f"● {title}" if s.get("running") else f"  {title}"
            act = QAction(label, self._menu)
            act.setToolTip("运行中" if s.get("running") else "空闲")
            act.triggered.connect(self.show_window)
            self._menu.insertAction(self._act_start, act)
            self._session_actions.append(act)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window.emit()
        elif reason == QSystemTrayIcon.ActivationReason.Trigger:
            # Left-click (SNI Activate): show the window (common tray UX).
            # On Clarion, left-click calls Activate because ItemIsMenu is false.
            self.show_window.emit()
        elif reason == QSystemTrayIcon.ActivationReason.Context:
            # Fallback: some trays fire Context without rendering the native
            # menu. (On SNI DEs like Clarion the native menu is shown and
            # Context is not fired, so this is a no-op there.)
            self._menu.exec_(QCursor.pos())
