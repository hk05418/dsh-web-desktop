"""Application configuration (JSON under the user config dir)."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import get_origin, get_type_hints

if os.name == "nt":
    # Windows: %APPDATA%\dsh_desktop (per-user Roaming config).
    CONFIG_DIR = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "dsh_desktop"
else:
    # Linux/macOS: $XDG_CONFIG_HOME/dsh_desktop (defaults to ~/.config).
    CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "dsh_desktop"
CONFIG_PATH = CONFIG_DIR / "config.json"


def is_valid_dsh_repo(path: str) -> bool:
    """True if ``path`` is a usable deepseek-harness checkout.

    A valid checkout contains the DSH CLI entry (``apps/cli/src/bin.ts``) — the
    file ``pnpm dsh`` runs. This is specific to deepseek-harness (a plain
    ``package.json`` is not enough).
    """
    p = Path(path)
    if not p.is_dir():
        return False
    return (p / "apps" / "cli" / "src" / "bin.ts").is_file()


def find_app_icon() -> Path | None:
    """Locate the app icon (``dsh-desktop.png``), or None if absent.

    - Nuitka bundle: next to the executable (``<exe_dir>/dsh-desktop.png``).
    - venv (source run): at the project root (two levels above this package).
    """
    candidates: list[Path] = []
    try:
        candidates.append(Path(sys.executable).resolve().parent / "dsh-desktop.png")
    except Exception:  # noqa: BLE001
        pass
    # config.py is at <project>/src/dsh_desktop/config.py -> project root is 2 up
    candidates.append(Path(__file__).resolve().parent.parent.parent / "dsh-desktop.png")
    for c in candidates:
        if c.is_file():
            return c
    return None


@dataclass
class Config:
    # Where `pnpm dsh web` is launched from (the deepseek-harness checkout).
    repo_dir: str = str(Path.home() / "deepseek-harness")
    # Server command (argv[0] + args); `--no-open --port <port>` is appended.
    # On Windows, pnpm is a batch script (pnpm.cmd), not pnpm.exe.
    server_command: list[str] = field(
        default_factory=lambda: (
            ["pnpm.cmd", "dsh", "web"] if os.name == "nt" else ["pnpm", "dsh", "web"]
        )
    )
    # 0 = let the OS pick a free port.
    port: int = 0
    auto_start_server: bool = True
    auto_restart_on_crash: bool = True
    # Force CPU rendering (no GPU). Default is platform-aware: True on Linux
    # (GPU-less machines fail the Vulkan/GBM probe and the software-rendering
    # fallback can leave a region unpainted), False on Windows/macOS (GPU
    # rendering works). A user can override in config.json.
    disable_gpu: bool = field(
        default_factory=lambda: os.name == "posix" and sys.platform == "linux"
    )
    hide_to_tray: bool = True
    zoom: float = 1.0
    # Global shortcut to show/hide the window (Qt shortcut syntax, e.g.
    # "Ctrl+Shift+D"). Empty string disables it.
    global_shortcut: str = "Ctrl+Shift+D"
    # Base64-encoded QMainWindow.saveGeometry(); restored on next launch so the
    # window opens where the user left it.
    window_geometry: str = ""
    # Editor used to open config files (e.g. "emacs", "code", "vim"). Empty =
    # fall back to the system default (QDesktopServices.openUrl), which may show
    # an "Open With…" dialog if no default app is associated with the file type.
    editor: str = ""
    # Attach mode: paste the whole `dsh web: http://.../?token=...` line (or a
    # plain URL carrying ?token=) to attach to an externally started server.
    attach_line: str = ""
    # Set True after the first-run onboarding completes (suppresses the welcome).
    onboarding_done: bool = False

    @classmethod
    def load(cls) -> "Config":
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except (json.JSONDecodeError, OSError) as e:
            print(f"[config] 配置文件读取失败（{e}），使用默认值", flush=True)
            return cls()
        if not isinstance(raw, dict):
            print("[config] 配置文件应为 JSON 对象，使用默认值", flush=True)
            return cls()
        known = set(cls.__dataclass_fields__)
        kwargs = {k: v for k, v in raw.items() if k in known}
        try:
            # Dataclasses don't validate types; a wrong type (e.g. "port": "abc")
            # would slip through and break the server command later. Check each
            # field against its annotation.
            hints = get_type_hints(cls)
            for k, v in kwargs.items():
                expected = hints[k]
                origin = get_origin(expected) or expected
                if expected is bool:
                    ok = isinstance(v, bool)
                elif origin is int:
                    ok = isinstance(v, int) and not isinstance(v, bool)
                elif origin is float:
                    ok = isinstance(v, (int, float)) and not isinstance(v, bool)
                elif origin is str:
                    ok = isinstance(v, str)
                elif origin is list:
                    ok = isinstance(v, list)
                else:
                    ok = True
                if not ok:
                    raise TypeError(
                        f"{k} 应为 {origin.__name__}，实际为 {type(v).__name__}"
                    )
            return cls(**kwargs)
        except (TypeError, ValueError) as e:
            print(f"[config] 配置文件字段无效（{e}），使用默认值", flush=True)
            return cls()

    def save(self) -> None:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
