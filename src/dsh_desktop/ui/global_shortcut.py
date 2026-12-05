"""True system-wide keyboard shortcut on X11 via XGrabKey (python-xlib).

Qt's ``Qt.ApplicationShortcut`` only fires while the application has focus.
Once the window is hidden to the tray the app loses focus and the shortcut
stops firing — so it cannot be used to bring the window back. On X11 we grab
the key combo on the root window with ``XGrabKey``; the window manager then
delivers the key to us even when another application is focused.

If the combo is already grabbed (e.g. by the WM itself) the grab fails and
``start()`` returns False so the caller can fall back to an app-level
shortcut. Non-Linux platforms (or missing python-xlib / DISPLAY) also return
False.
"""
from __future__ import annotations

import os
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal

# X11 modifier masks.
_SHIFT = 1 << 0
_LOCK = 1 << 1
_CONTROL = 1 << 2
_MOD1 = 1 << 3  # Alt
_MOD2 = 1 << 4  # NumLock
_MOD4 = 1 << 6  # Super/Meta

_MODIFIERS = {
    "ctrl": _CONTROL,
    "control": _CONTROL,
    "shift": _SHIFT,
    "alt": _MOD1,
    "option": _MOD1,
    "meta": _MOD4,
    "super": _MOD4,
    "win": _MOD4,
}

# Key-name aliases beyond what X keysym strings already cover.
_KEY_ALIASES = {
    "space": "space",
    "return": "Return",
    "enter": "Return",
    "esc": "Escape",
    "delete": "Delete",
    "ins": "Insert",
    "tab": "Tab",
}

# Debounce: ignore auto-repeat re-triggers within this window (ms).
_DEBOUNCE_MS = 300


class GlobalShortcut(QObject):
    """System-wide key combo on X11; emits ``triggered`` on each press."""

    triggered = Signal()

    def __init__(self, spec: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._spec = spec
        self._keysym = 0
        self._modifiers = 0
        self._display = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._ok = False
        self._last_trigger = 0.0

    @property
    def active(self) -> bool:
        """True when the system-wide grab is in effect."""
        return self._ok

    def start(self) -> bool:
        """Grab the combo on the X11 root window. False if unavailable/failed."""
        if sys.platform != "linux" or not os.environ.get("DISPLAY"):
            return False
        try:
            from Xlib import XK  # noqa: F401
        except ImportError:
            return False
        keysym, modifiers = self._parse()
        if keysym is None:
            return False
        self._keysym = keysym
        self._modifiers = modifiers
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        if not self._ready.wait(3.0):
            return False
        return self._ok

    def stop(self) -> None:
        """Release the grab and stop the event thread."""
        self._stop.set()
        if self._display is not None:
            # Closing the connection releases all grabs and unblocks the
            # worker's next_event().
            try:
                self._display.close()
            except Exception:  # noqa: BLE001 - best effort
                pass
            self._display = None

    def _parse(self) -> tuple[int | None, int]:
        from Xlib import XK

        parts = [p.strip() for p in self._spec.split("+") if p.strip()]
        if not parts:
            return None, 0
        mods = 0
        for m in parts[:-1]:
            mods |= _MODIFIERS.get(m.lower(), 0)
        name = _KEY_ALIASES.get(parts[-1].lower(), parts[-1])
        ks = XK.string_to_keysym(name)
        if not ks:
            return None, 0
        return ks, mods

    def _run(self) -> None:
        from Xlib import X, display as xdisplay

        try:
            self._display = xdisplay.Display()
            root = self._display.screen().root
            keycode = self._display.keysym_to_keycode(self._keysym)
            # Grab with/without CapsLock (Lock) and NumLock (Mod2) so the combo
            # works regardless of those lock states.
            for extra in (0, _LOCK, _MOD2, _LOCK | _MOD2):
                root.grab_key(
                    keycode,
                    self._modifiers | extra,
                    owner_events=False,
                    pointer_mode=X.GrabModeAsync,
                    keyboard_mode=X.GrabModeAsync,
                )
            self._display.flush()
            self._ok = True
        except Exception:  # noqa: BLE001 - grab failed (WM owns the combo)
            self._ok = False
        finally:
            self._ready.set()
        if not self._ok:
            return
        while not self._stop.is_set():
            try:
                ev = self._display.next_event()
            except Exception:  # noqa: BLE001 - display closed
                break
            if ev.type == X.KeyPress and ev.detail == keycode:
                now = time.monotonic()
                if (now - self._last_trigger) * 1000 < _DEBOUNCE_MS:
                    continue  # auto-repeat
                self._last_trigger = now
                # Cross-thread emit: Qt delivers it queued to the GUI thread.
                self.triggered.emit()
