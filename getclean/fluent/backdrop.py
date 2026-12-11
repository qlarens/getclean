"""Translucent window backdrop: acrylic tinted with the accent color.

On Windows 11 (22H2+) the desktop shows through DWM's own acrylic material and
only the accent tint is painted here. Elsewhere, or for screenshots, a blurred
image of what is behind the window can be supplied to simulate the material.
"""
from __future__ import annotations

import os
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from .theme import Palette, rgba

# How much of the accent is mixed into the tint, and how opaque the tint is.
ACCENT_MIX = {True: 0.30, False: 0.16}
TINT_OPACITY = {True: 0.58, False: 0.55}


def mix(first: QColor, second: QColor, amount: float) -> QColor:
    return QColor.fromRgbF(*(a * (1 - amount) + b * amount for a, b in zip(first.getRgbF()[:3], second.getRgbF()[:3])))


def tint_colors(p: Palette, accent_tint: bool = True) -> tuple[QColor, QColor]:
    """Top-left and bottom-right colors of the tint: the accent shows most near the navigation pane."""
    base = rgba("#1c1c1c" if p.dark else "#f3f3f3")
    accent = rgba(p.accent)
    amount = ACCENT_MIX[p.dark] if accent_tint else 0.0
    start, end = mix(base, accent, amount), mix(base, accent, amount * 0.35)
    for color in (start, end):
        color.setAlphaF(TINT_OPACITY[p.dark])
    return start, end


def enable_system_backdrop(widget: QWidget, dark: bool) -> bool:
    """Ask DWM for acrylic behind the whole window (Windows 11 22H2+). Returns False elsewhere."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class Margins(ctypes.Structure):
        _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]

    try:
        dwm = ctypes.WinDLL("dwmapi")
        hwnd = wintypes.HWND(int(widget.winId()))
        dark_mode, backdrop = ctypes.c_int(1 if dark else 0), ctypes.c_int(3)  # DWMSBT_TRANSIENTWINDOW: acrylic.
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode))  # Immersive dark mode.
        if dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(Margins(-1, -1, -1, -1))) != 0:
            return False
        return dwm.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop), ctypes.sizeof(backdrop)) == 0  # System backdrop type.
    except (OSError, AttributeError):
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
    """Paints the window background: system acrylic, simulated acrylic, or a solid fallback."""

    def __init__(self, palette: Palette, parent=None):
        super().__init__(parent)
        self.palette_value = palette
        self.accent_tint = True
        self.system = False          # DWM draws acrylic behind us.
        self.behind: QPixmap | None = None  # Blurred desktop under the window, for screenshots.
        self.grain = QPixmap.fromImage(noise())

    def paintEvent(self, event):
        p = self.palette_value
        painter = QPainter(self)
        rect = QRectF(self.rect())
        if self.behind is not None:
            painter.drawPixmap(rect, self.behind, QRectF(0, 0, self.behind.width() / self.behind.devicePixelRatio(),
                                                         self.behind.height() / self.behind.devicePixelRatio()))
            # Luminosity layer: keeps text readable over any wallpaper.
            painter.fillRect(rect, rgba("#2a2a2a" if p.dark else "#fafafa", 0.40))
        elif not self.system:
            painter.fillRect(rect, rgba(p.base))
        start, end = tint_colors(p, self.accent_tint)
        gradient = QLinearGradient(QPointF(0, 0), QPointF(rect.width(), rect.height()))
        gradient.setColorAt(0, start)
        gradient.setColorAt(1, end)
        painter.fillRect(rect, gradient)
        if self.accent_tint:
            glow = QRadialGradient(QPointF(rect.width() * 0.08, rect.height() * 0.05), rect.width() * 0.55)
            accent = QColor(p.accent)
            accent.setAlphaF(0.20 if p.dark else 0.10)
            glow.setColorAt(0, accent)
            accent.setAlphaF(0)
            glow.setColorAt(1, accent)
            painter.fillRect(rect, glow)
        if self.behind is not None or self.system:
            painter.drawTiledPixmap(rect, self.grain)
