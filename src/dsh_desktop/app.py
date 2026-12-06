"""Application assembly: Qt app, single instance, server, probe, window, tray."""
from __future__ import annotations

import os
import sys
from urllib.parse import parse_qs, urlsplit

from PySide6.QtCore import QDir, QLockFile, Qt
from PySide6.QtWidgets import QApplication

from .config import Config
from .probe.worker import ProbeWorker
from .server.capture import ReadyInfo, parse_ready_line
from .server.manager import ServerManager
from .ui.main_window import MainWindow
from .ui.tray import TrayController

_app: QApplication | None = None
_lock: QLockFile | None = None


def quit_app() -> None:
    """Shared quit path (window and tray both funnel here)."""
    assert _app is not None
    _app.quit()


def _parse_attach(line: str) -> ReadyInfo | None:
    """Accept the printed `dsh web: ...` line or a plain URL carrying ?token=."""
    ready = parse_ready_line(line)
    if ready is not None:
        return ready
    stripped = line.strip()
    if "://" in stripped:
        parts = urlsplit(stripped)
        token = parse_qs(parts.query).get("token", [""])[0]
        if token:
            return ReadyInfo(base=f"{parts.scheme}://{parts.netloc}".rstrip("/"), token=token)
    return None


def _active_fcitx5_base() -> "Path | None":
    """The plugin-base dir Qt actually searches (contains ``platforminputcontexts/``).

    - Nuitka standalone: ``<PySide6>/qt-plugins`` — Nuitka's pyside6 plugin sets
      QCoreApplication library paths to exactly this dir, so the fcitx5 plugin
      must live here to be found at runtime. Detected by the dir's presence.
    - venv (from source): ``<PySide6>/Qt/plugins``.
    """
    from pathlib import Path

    try:
        import PySide6

        p = Path(PySide6.__file__).resolve().parent
    except Exception:
        return None
    nuitka_base = p / "qt-plugins"
    if nuitka_base.is_dir():
        return nuitka_base
    return p / "Qt" / "plugins"


def _ensure_fcitx5_plugin() -> None:
    """Ensure the fcitx5 input-context plugin is present in this app's Qt.

    Linux/X11 only: Qt6 drives fcitx5 through the platforminputcontexts plugin,
    which the PySide6 wheel from PyPI does NOT ship, so Chinese input silently
    fails (no candidate window). If the plugin is missing from the app's Qt
    (venv or frozen bundle), copy it from the system Qt (requires matching
    major.minor version — the plugin is ABI-bound to Qt). Idempotent: a no-op
    once present. On Windows/macOS the OS provides the IME, so this is a no-op.
    """
    if sys.platform != "linux":
        return
    import shutil
    from pathlib import Path

    name = "libfcitx5platforminputcontextplugin.so"
    base = _active_fcitx5_base()
    if base is None:
        return
    target_dir = base / "platforminputcontexts"
    if (target_dir / name).exists():
        return  # already present in the dir Qt searches
    src = next(
        (
            Path(p)
            for p in (
                f"/usr/lib/qt6/plugins/platforminputcontexts/{name}",
                f"/usr/lib64/qt6/plugins/platforminputcontexts/{name}",
                f"/usr/lib/x86_64-linux-gnu/qt6/plugins/platforminputcontexts/{name}",
            )
            if Path(p).exists()
        ),
        None,
    )
    if src is None:
        print(
            "[ime] fcitx5 input plugin missing from app and system Qt; "
            "Chinese input may not work on X11",
            flush=True,
        )
        return
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target_dir / name)
        print(f"[ime] copied fcitx5 input plugin from {src} to {target_dir}", flush=True)
    except OSError as e:  # noqa: BLE001 - report
        print(f"[ime] failed to copy fcitx5 plugin to {target_dir}: {e}", flush=True)


def _ensure_repo_dir(config: Config) -> bool:
    """Ensure ``config.repo_dir`` is a valid DSH checkout; prompt to pick if not.

    Shown at launch whenever the configured dir is missing/invalid. Lets the
    user choose the deepseek-harness checkout via a directory picker; a valid
    selection is written back to the config. Returns True to proceed, False to
    exit (user cancelled or no valid dir chosen).
    """
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from .config import is_valid_dsh_repo

    if is_valid_dsh_repo(config.repo_dir):
        return True

    QMessageBox.warning(
        None,
        "DSH 目录未就绪",
        f"未找到有效的 deepseek-harness 检出：\n{config.repo_dir}\n\n"
        "有效检出需包含 apps/cli/src/bin.ts。\n"
        "请选择 deepseek-harness 检出目录（或取消退出）。",
    )
    while True:
        initial = (
            str(Path(config.repo_dir))
            if Path(config.repo_dir).exists()
            else str(Path.home())
        )
        path = QFileDialog.getExistingDirectory(
            None, "选择 deepseek-harness 检出目录", initial
        )
        if not path:
            return False  # cancelled
        if is_valid_dsh_repo(path):
            config.repo_dir = path
            config.save()
            print(f"[config] repo_dir 更新为 {path}", flush=True)
            return True
        QMessageBox.warning(
            None,
            "目录无效",
            f"所选目录不是有效的 deepseek-harness 检出（缺少 apps/cli/src/bin.ts）：\n"
            f"{path}\n\n请重新选择，或取消退出。",
        )


def main() -> int:
    global _app, _lock
    config = Config.load()
    if config.disable_gpu:
        # Deterministic CPU rendering: skip the Vulkan/GBM probe (which fails on
        # GPU-less machines) and force compositing onto the CPU. This avoids the
        # software-rendering fallback that can leave an initial region unpainted.
        os.environ.setdefault(
            "QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-gpu-compositing"
        )
    # X11 Chinese input: ensure the fcitx5 platforminputcontexts plugin is
    # present in this venv's Qt (the PyPI wheel omits it). Must run before the
    # QApplication is constructed (plugins are discovered at platform init).
    _ensure_fcitx5_plugin()

    _app = QApplication(sys.argv)
    _app.setApplicationName("dsh-desktop")
    _app.setOrganizationName("dsh-desktop")

    _lock = QLockFile(QDir.tempPath() + "/dsh-desktop.lock")
    if not _lock.tryLock(100):
        print("dsh-desktop 已在运行")
        return 0

    attach = _parse_attach(config.attach_line) if config.attach_line else None

    # Onboarding (first run): welcome + pick the DSH checkout. Skipped in
    # attach mode and after the first run (onboarding_done).
    if attach is None and not config.onboarding_done:
        from .ui.onboarding import show_onboarding

        show_onboarding(config)

    # First-launch / invalid-dir detection: ensure repo_dir is a valid DSH
    # checkout (prompt to pick). Skipped in attach mode (external server).
    if attach is None and not _ensure_repo_dir(config):
        _lock.unlock()
        return 1

    server = ServerManager(config)
    probe = ProbeWorker(server.target)
    window = MainWindow(config, server, probe)
    tray = TrayController(config, server, probe)
    # Native notifications: alert the user when a task completes (running count
    # drops), even while the window is hidden in the tray.
    from PySide6.QtGui import QIcon

    from .config import find_app_icon
    from .ui.notifier import TaskNotifier

    _icon_path = find_app_icon()
    _notifier = TaskNotifier(
        tray.tray_icon, QIcon(str(_icon_path)) if _icon_path else None
    )
    probe.status.connect(_notifier.on_status)
    probe.sessions.connect(_notifier.on_sessions)
    # Global shortcut to show/hide the window. On X11 this is a true
    # system-wide grab (XGrabKey), so it works even after the window is hidden
    # and the app loses focus. If the grab fails (combo owned by the WM, no
    # X11, non-Linux) it falls back to an app-level shortcut.
    def _toggle_window() -> None:
        if window.isVisible():
            window.hide()
        else:
            window.show()
            window.raise_()
            window.activateWindow()

    _shortcut = None
    if config.global_shortcut:
        from .ui.global_shortcut import GlobalShortcut

        _shortcut = GlobalShortcut(config.global_shortcut, _app)
        if _shortcut.start():
            _shortcut.triggered.connect(_toggle_window)
            print(f"[shortcut] 全局快捷键 {config.global_shortcut} 已注册（系统级）", flush=True)
        else:
            # Fallback: app-level shortcut (only fires while the app has focus).
            from PySide6.QtGui import QKeySequence, QShortcut

            print(
                f"[shortcut] 全局快捷键 {config.global_shortcut} 注册失败"
                "（可能被窗口管理器占用或非 X11 环境），回退为应用内快捷键",
                flush=True,
            )
            _shortcut = QShortcut(QKeySequence(config.global_shortcut), _app)
            _shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
            _shortcut.activated.connect(_toggle_window)
    # Console visibility when launched from a terminal (log window shows the
    # same lines; probe status is shown in the status bar, not printed).
    server.log_line.connect(lambda line: print(f"[log] {line}", flush=True))
    tray.show_window.connect(lambda: (window.show(), window.raise_(), window.activateWindow()))
    tray.start_server.connect(server.start)
    tray.stop_server.connect(server.stop)
    tray.open_log.connect(window.open_log)
    tray.quit_app.connect(window.request_quit)

    if attach is not None:
        server.log_line.emit("attach 模式：连接外部 dsh web 实例（不托管进程）")
        server.attach(attach)
    elif config.auto_start_server:
        server.start()

    # NOTE: the window is shown by MainWindow once the URL is known (load_ready)
    # or on server failure. Showing an empty webview first and loading the URL
    # ~10s later leaves a stale white region in the software-rendering compositor.
    probe.start()
    rc = _app.exec()
    probe.request_stop()
    probe.wait(3_000)
    if _shortcut is not None and hasattr(_shortcut, "stop"):
        _shortcut.stop()  # release the X11 key grab
    server.shutdown()
    _lock.unlock()
    return rc
