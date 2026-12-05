"""Generate Windows .ico and macOS .icns from dsh-desktop.png (512x512).

Usage: uv run python scripts/make_icons.py

- .ico: Pillow writes multi-size ICO directly (16..256).
- .icns: pure-Python container writer (PNG-based entries ic07..ic16, supported
  since macOS 10.7). No iconutil needed, so this works on any OS.

Outputs dsh-desktop.ico and dsh-desktop.icns next to the source PNG.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "dsh-desktop.png"

# (icns type, pixel size) — PNG-based entries, the standard iconutil mapping
# (each physical size appears in an @1x and an @2x slot; both are kept for
# maximum compatibility, as iconutil produces).
ICNS_ENTRIES = [
    ("ic11", 16),    # 16x16
    ("ic12", 32),    # 16x16 @2x
    ("ic13", 32),    # 32x32
    ("ic14", 64),    # 32x32 @2x
    ("ic07", 128),   # 128x128
    ("ic15", 256),   # 128x128 @2x
    ("ic08", 256),   # 256x256
    ("ic16", 512),   # 256x256 @2x
    ("ic09", 512),   # 512x512
    ("ic10", 1024),  # 512x512 @2x
]

ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def make_ico(src: Path, dst: Path) -> None:
    img = Image.open(src).convert("RGBA")
    img.save(dst, sizes=[(s, s) for s in ICO_SIZES])
    print(f"wrote {dst} ({dst.stat().st_size} bytes)")


def make_icns(src: Path, dst: Path) -> None:
    img = Image.open(src).convert("RGBA")
    blobs: list[bytes] = []
    for type_code, size in ICNS_ENTRIES:
        png = _png_bytes(img, size)
        entry = type_code.encode("ascii") + struct.pack(">I", len(png) + 8) + png
        blobs.append(entry)
    header = b"icns" + struct.pack(">I", 8 + sum(len(b) for b in blobs))
    dst.write_bytes(header + b"".join(blobs))
    print(f"wrote {dst} ({dst.stat().st_size} bytes)")


def _png_bytes(img: Image.Image, size: int) -> bytes:
    import io

    out = io.BytesIO()
    img.resize((size, size), Image.LANCZOS).save(out, format="PNG")
    return out.getvalue()


def main() -> int:
    if not SRC.is_file():
        print(f"missing source PNG: {SRC}", file=sys.stderr)
        return 1
    make_ico(SRC, ROOT / "dsh-desktop.ico")
    make_icns(SRC, ROOT / "dsh-desktop.icns")
    return 0


if __name__ == "__main__":
    sys.exit(main())
