"""Window backdrop: acrylic tinted with the accent color.

On Windows 11 (22H2+) the desktop shows through DWM's own acrylic material and
only the accent tint is painted here. Elsewhere the backdrop is solid, with the
same accent tint. For screenshots a blurred image of what is behind the window
can be supplied to show the material.
"""
from __future__ import annotations

import os
import random
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from .controls import P
from .theme import Palette, rgba

# How much of the accent is mixed into the tint, and how opaque the tint is over acrylic.
ACCENT_MIX = {True: 0.30, False: 0.16}
TINT_OPACITY = {True: 0.58, False: 0.55}
ACRYLIC_BUILD = 22621  # Windows 11 22H2: DWMWA_SYSTEMBACKDROP_TYPE.


def windows_build() -> int:
    return sys.getwindowsversion().build if os.name == "nt" else 0


def supported() -> bool:
    """Whether the system can draw acrylic behind the window."""
    return windows_build() >= ACRYLIC_BUILD


def mix(first: QColor, second: QColor, amount: float) -> QColor:
    return QColor.fromRgbF(*(a * (1 - amount) + b * amount for a, b in zip(first.getRgbF()[:3], second.getRgbF()[:3])))


def tint_colors(p: Palette, opacity: float | None = None) -> tuple[QColor, QColor]:
    """Top-left and bottom-right colors of the tint: the accent shows most near the navigation pane."""
    base = rgba("#1c1c1c" if p.dark else "#f3f3f3")
    accent = rgba(p.accent)
    amount = ACCENT_MIX[p.dark]
    start, end = mix(base, accent, amount), mix(base, accent, amount * 0.35)
    for color in (start, end):
        color.setAlphaF(TINT_OPACITY[p.dark] if opacity is None else opacity)
    return start, end


def set_window_theme(widget: QWidget, dark: bool, acrylic: bool) -> bool:
    """Dark or light title bar and, on Windows 11, acrylic behind the whole window. Returns whether acrylic is on."""
    build = windows_build()
    if not build:
        return False
    import ctypes
    from ctypes import wintypes

    class Margins(ctypes.Structure):
        _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]

    try:
        dwm = ctypes.WinDLL("dwmapi")
        hwnd = wintypes.HWND(int(widget.winId()))
        dark_mode = ctypes.c_int(1 if dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE: 20 since Windows 10 20H1, 19 before.
        dwm.DwmSetWindowAttribute(hwnd, 20 if build >= 19041 else 19, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode))
        if build < ACRYLIC_BUILD:
            return False
        if dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins(-1, -1, -1, -1))) != 0:
            return False
        backdrop = ctypes.c_int(3 if acrylic else 1)  # DWMSBT_TRANSIENTWINDOW (acrylic) or DWMSBT_NONE.
        result = dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
        return acrylic and result == 0
    except (OSError, AttributeError, ValueError):
        return False


def blurred(pixmap: QPixmap, radius: int = 28) -> QPixmap:
    """A cheap, smooth blur: shrink, then enlarge with filtering (twice)."""
    image = pixmap.toImage()
    size = image.size()
    for factor in (radius, radius // 2):
        small = image.scaled(max(1, size.width() // factor), max(1, size.height() // factor),
                             Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        image = small.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    result = QPixmap.fromImage(image)
    result.setDevicePixelRatio(pixmap.devicePixelRatio())
    return result


def noise(size: int = 128, strength: int = 7) -> QImage:
    """The faint grain of acrylic."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    generator = random.Random(4)
    for y in range(size):
        for x in range(size):
            value = generator.randint(0, 255)
            image.setPixelColor(x, y, QColor(value, value, value, strength))
    return image


class Backdrop(QWidget):
    """Paints the window background: tint over system acrylic, over a supplied image, or a solid tinted fill."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.translucent = True       # The user's setting.
        self.system = False           # DWM draws acrylic behind us.
        self.behind: QPixmap | None = None  # Blurred desktop under the window, for screenshots.
        self.grain = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        rect = QRectF(self.rect())
        acrylic = self.translucent and (self.system or self.behind is not None)
        if acrylic and self.behind is not None:
            painter.drawPixmap(rect, self.behind, QRectF(0, 0, self.behind.width() / self.behind.devicePixelRatio(),
                                                         self.behind.height() / self.behind.devicePixelRatio()))
            # Luminosity layer: keeps text readable over any wallpaper.
            painter.fillRect(rect, rgba("#2a2a2a" if p.dark else "#fafafa", 0.40))
        elif not acrylic:
            painter.fillRect(rect, rgba(p.base))
        start, end = tint_colors(p, None if acrylic else 0.22)
        gradient = QLinearGradient(QPointF(0, 0), QPointF(rect.width(), rect.height()))
        gradient.setColorAt(0, start)
        gradient.setColorAt(1, end)
        painter.fillRect(rect, gradient)
        glow = QRadialGradient(QPointF(rect.width() * 0.08, rect.height() * 0.05), rect.width() * 0.55)
        accent = QColor(p.accent)
        accent.setAlphaF((0.20 if p.dark else 0.10) * (1 if acrylic else 0.6))
        glow.setColorAt(0, accent)
        accent.setAlphaF(0)
        glow.setColorAt(1, accent)
        painter.fillRect(rect, glow)
        if acrylic:
            if self.grain is None:
                self.grain = QPixmap.fromImage(noise())
            painter.drawTiledPixmap(rect, self.grain)
