"""Update check: query the latest GitHub Release and compare versions.

Read-only and best-effort: a network failure just reports an error, it never
blocks or breaks the app. The check runs on a QThread so the UI stays responsive.
"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

REPO = "hk05418/dsh-web-desktop"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASE_PAGE = f"https://github.com/{REPO}/releases"


def parse_version(tag: str) -> tuple[int, ...]:
    """Parse ``v0.1.2`` / ``0.1.2`` into ``(0, 1, 2)``; ``()`` when unparseable.

    Only the leading digits of each dot-separated part are used, so suffixes
    like ``0.1.2-beta`` still parse as ``(0, 1, 2)``.
    """
    parts: list[int] = []
    for p in tag.strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def is_newer(latest: str, current: str) -> bool:
    """True if ``latest`` is a strictly newer version than ``current``.

    Returns False when either side is unparseable (e.g. current is ``dev``),
    so a bad version string never triggers a false "update available".
    """
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return a > b


class UpdateChecker(QThread):
    """Fetches the latest release tag; emits ``result((tag, error))``."""

    result = Signal(object, object)  # (tag: str | None, error: str | None)

    def run(self) -> None:  # noqa: D102 - QThread entry
        try:
            import httpx

            r = httpx.get(LATEST_URL, timeout=10.0, headers={"Accept": "application/vnd.github+json"})
            r.raise_for_status()
            tag = str(r.json().get("tag_name", "")).strip()
            self.result.emit(tag or None, None)
        except Exception as e:  # noqa: BLE001 - report any transport/parse failure
            self.result.emit(None, str(e))
