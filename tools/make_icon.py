"""Write artifacts/GetClean.ico: the app mark (a white sparkle on a Windows-blue tile) in every size Windows uses."""
from pathlib import Path
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from getclean.fluent import controls as ui  # noqa: E402
from getclean.fluent.theme import WINDOWS_BLUE, palette  # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def png(size: int) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not ui.app_mark(size, 1.0).toImage().save(buffer, "PNG"):
        raise RuntimeError(f"Could not render the {size}px icon")
    return bytes(buffer.data())


def main():
    QApplication([])
    ui.set_palette(palette(False, WINDOWS_BLUE))
    images = [png(size) for size in SIZES]
    # ICO header, one directory entry per size (PNG-compressed images), then the images.
    data = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, image in zip(SIZES, images):
        data += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    destination = ROOT / "artifacts" / "GetClean.ico"
    destination.parent.mkdir(exist_ok=True)
    destination.write_bytes(data + b"".join(images))
    print(destination)


if __name__ == "__main__":
    main()
