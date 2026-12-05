"""Qt clipboard bridge for the embedded web view.

QtWebEngine (Chromium) does not reliably honor the async Clipboard API or the
``execCommand('copy')`` fallback that the web frontend uses for its code-block
copy buttons — in a regular browser the same buttons work, but inside the
desktop webview the write silently fails. This bridge gives the page a direct
path to the native Qt clipboard:

- An injected script defines ``window.dshDesktop.copyToClipboard(text)`` which
  parks the text in a global slot (``window.__dshClipboardText``).
- A short-interval QTimer polls that slot via ``runJavaScript`` and, when new
  text appears, writes it with ``QApplication.clipboard().setText`` and clears
  the slot.

The web frontend is told (via the injected script) that the bridge is present,
so its copy path prefers it when available and otherwise falls back to the
standard browser clipboard (unchanged behavior in a real browser).
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineScript
from PySide6.QtWidgets import QApplication

# Poll interval: short enough that a copy feels instant, long enough to be
# negligible overhead when idle.
POLL_MS = 40

# Injected at document creation so window.dshDesktop exists before any page
# script runs. The copyToClipboard call is synchronous from the page's point of
# view (it just parks the text); the actual clipboard write happens on the Qt
# side within ~POLL_MS.
_BRIDGE_SCRIPT = r"""
window.__dshClipboardText = '';
window.dshDesktop = {
  clipboard: true,
  copyToClipboard: function (text) {
    window.__dshClipboardText = (text == null) ? '' : String(text);
  }
};
"""


class ClipboardBridge(QObject):
    """Parks web-initiated clipboard writes and flushes them to the Qt clipboard."""

    def __init__(self, page: QWebEnginePage, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._page = page
        self._last = ""
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._install_script()
        self._timer.start()

    def _install_script(self) -> None:
        script = QWebEngineScript()
        script.setName("dsh-desktop-clipboard-bridge")
        script.setSourceCode(_BRIDGE_SCRIPT)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self._page.profile().scripts().insert(script)

    def _poll(self) -> None:
        # Read the parked text; the callback fires on the GUI thread.
        self._page.runJavaScript(
            "window.__dshClipboardText", self._on_text
        )

    def _on_text(self, text: object) -> None:
        # runJavaScript yields a Python str for a JS string, None for undefined.
        if not isinstance(text, str) or text == "" or text == self._last:
            return
        QApplication.clipboard().setText(text)
        self._last = text
        # Clear the slot so an identical re-copy is still picked up next time.
        self._page.runJavaScript("window.__dshClipboardText = ''")

    def stop(self) -> None:
        self._timer.stop()
