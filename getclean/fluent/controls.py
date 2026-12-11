"""WinUI 3 controls drawn with Qt: the parts of WinUI that Qt widgets do not look like by default."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from .theme import Palette, font, palette, rgba

ICONS = Path(__file__).resolve().parent / "icons"
_palette = palette(True)


def set_palette(value: Palette):
    global _palette
    _palette = value
    icon_pixmap.cache_clear()


def P() -> Palette:
    return _palette


def color_hex(color: QColor | str) -> str:
    color = rgba(color) if isinstance(color, str) else color
    return color.name(QColor.NameFormat.HexRgb)


@lru_cache(maxsize=512)
def _svg(name: str, filled: bool) -> str:
    path = ICONS / f"{name}_{'filled' if filled else 'regular'}.svg"
    return path.read_text(encoding="utf-8")


@lru_cache(maxsize=1024)
def icon_pixmap(name: str, color: str, size: int = 16, filled: bool = False, ratio: float = 0) -> QPixmap:
    """A Fluent System Icon tinted with `color` ('#AARRGGBB' or '#RRGGBB')."""
    ratio = ratio or (QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1)
    tint = rgba(color)
    svg = _svg(name, filled).replace("#212121", tint.name(QColor.NameFormat.HexRgb))
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setOpacity(tint.alphaF())
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def label(text="", style="body", color=None, wrap=False):
    widget = QLabel(text)
    widget.setFont(font(style))
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    widget.setStyleSheet(f"color: {css_color(color or P().text)};")
    return widget


def css_color(color) -> str:
    c = rgba(color) if isinstance(color, str) else color
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {c.alphaF():.3f})"


def rotated(pixmap: QPixmap, degrees: float) -> QPixmap:
    result = pixmap.transformed(QTransform().rotate(degrees), Qt.TransformationMode.SmoothTransformation)
    result.setDevicePixelRatio(pixmap.devicePixelRatio())
    return result


class Icon(QLabel):
    def __init__(self, name, size=16, color=None, filled=False, rotation=0, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        pixmap = icon_pixmap(name, color or P().text, size, filled)
        self.setPixmap(rotated(pixmap, rotation) if rotation else pixmap)


def button(text="", kind="", icon=None, callback=None, icon_color=None):
    widget = QPushButton(text)
    widget.setFont(font("body"))
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind:
        widget.setProperty("kind", kind)
    if icon:
        color = icon_color or (P().text_on_accent if kind == "accent" else P().text)
        from PySide6.QtGui import QIcon
        widget.setIcon(QIcon(icon_pixmap(icon, color, 16)))
        widget.setIconSize(QSize(16, 16))
    if callback:
        widget.clicked.connect(callback)
    return widget


def rounded(rect: QRectF, radius: float, corners=(True, True, True, True)) -> QPainterPath:
    """Rounded rectangle with a choice of corners: top-left, top-right, bottom-right, bottom-left."""
    tl, tr, br, bl = (radius if c else 0 for c in corners)
    path = QPainterPath()
    path.moveTo(rect.left() + tl, rect.top())
    path.lineTo(rect.right() - tr, rect.top())
    path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + tr)
    path.lineTo(rect.right(), rect.bottom() - br)
    path.quadTo(rect.right(), rect.bottom(), rect.right() - br, rect.bottom())
    path.lineTo(rect.left() + bl, rect.bottom())
    path.quadTo(rect.left(), rect.bottom(), rect.left(), rect.bottom() - bl)
    path.lineTo(rect.left(), rect.top() + tl)
    path.quadTo(rect.left(), rect.top(), rect.left() + tl, rect.top())
    return path


# Surfaces --------------------------------------------------------------------

class Mica(QWidget):
    """Window backdrop. On Windows 11 the real Mica material shows through instead."""

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, rgba(p.mica_tint))
        gradient.setColorAt(0.55, rgba(p.base))
        gradient.setColorAt(1, rgba(p.base))
        painter.fillRect(self.rect(), gradient)


class Layer(QWidget):
    """The content layer of a NavigationView: rounded top-left corner over Mica."""

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, 8, 8)
        path = rounded(rect, 8, (True, False, False, False))
        painter.fillPath(path, rgba(p.layer))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)


class Card(QFrame):
    def __init__(self, radius=4, secondary=False, corners=(True, True, True, True), parent=None):
        super().__init__(parent)
        self.radius, self.secondary, self.corners = radius, secondary, corners
        self.hoverable = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.corners)
        fill = p.card_secondary if self.secondary else p.card
        painter.fillPath(path, rgba(fill))
        if self.hoverable and self.underMouse():
            painter.fillPath(path, rgba(p.subtle_hover))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)


# Title bar and navigation ------------------------------------------------------

class TitleBar(QWidget):
    """Content extended into the title bar, as in WinUI apps (caption buttons drawn here only off Windows)."""

    def __init__(self, title, subtitle="", parent=None):
        super().__init__(parent)
        self.title, self.subtitle = title, subtitle
        self.setFixedHeight(48)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Back button (disabled), app icon, title.
        painter.drawPixmap(QPointF(14, 16), rotated(icon_pixmap("chevron_right", p.text_disabled, 16), 180))
        painter.drawPixmap(QPointF(48, 16), app_mark(16))
        painter.setFont(font("caption"))
        painter.setPen(rgba(p.text))
        painter.drawText(QRectF(74, 0, 300, 48), Qt.AlignmentFlag.AlignVCenter, self.title)
        if self.subtitle:
            width = QFontMetricsF(font("caption")).horizontalAdvance(self.title)
            painter.setPen(rgba(p.text_secondary))
            painter.drawText(QRectF(74 + width + 8, 0, 300, 48), Qt.AlignmentFlag.AlignVCenter, self.subtitle)
        # Caption buttons.
        x = self.width() - 46 * 3
        for glyph in ("subtract", "square", "dismiss"):
            painter.drawPixmap(QPointF(x + 15, 9), icon_pixmap(glyph, p.text, 16))
            x += 46


def app_mark(size: int) -> QPixmap:
    """GetClean's mark: a sparkle on an accent tile."""
    p = P()
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(ratio)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0, QColor(p.accent).lighter(135))
    gradient.setColorAt(1, QColor(p.accent))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * .25, size * .25)
    inner = round(size * .7)
    painter.drawPixmap(QPointF((size - inner) / 2, (size - inner) / 2), icon_pixmap("sparkle", "#ffffff", inner, True, ratio))
    painter.end()
    return pixmap


class NavItem(QAbstractButton):
    def __init__(self, text, glyph, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.glyph = glyph
        self.setCheckable(True)
        self.setAutoExclusive(False)
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.badge = ""

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(4, 2, -4, -2)
        if self.isChecked() or self.underMouse():
            painter.setBrush(rgba(p.subtle_hover if self.isChecked() else p.subtle_pressed))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 4, 4)
        if self.isChecked():
            painter.setBrush(rgba(p.accent_fill))
            painter.drawRoundedRect(QRectF(rect.left(), rect.center().y() - 8, 3, 16), 1.5, 1.5)
        painter.drawPixmap(QPointF(rect.left() + 12, rect.center().y() - 8), icon_pixmap(self.glyph, p.text, 16))
        painter.setFont(font("body"))
        painter.setPen(rgba(p.text))
        painter.drawText(rect.adjusted(44, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self.badge:
            painter.setFont(font("caption", 11, 600))
            metrics = QFontMetricsF(painter.font())
            width = metrics.horizontalAdvance(self.badge) + 12
            badge = QRectF(rect.right() - width - 8, rect.center().y() - 9, width, 18)
            painter.setBrush(rgba(p.accent_fill))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(badge, 9, 9)
            painter.setPen(rgba(p.text_on_accent))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.badge)


class NavigationView(QWidget):
    """Left pane of WinUI's NavigationView (expanded mode)."""
    current_changed = Signal(int)

    def __init__(self, items, footer=(), width=280, parent=None):
        super().__init__(parent)
        self.setFixedWidth(width)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 8)
        layout.setSpacing(2)
        self.items = []
        for text, glyph in items:
            self._add(layout, text, glyph)
        layout.addStretch()
        if footer:
            divider = QFrame()
            divider.setFixedHeight(1)
            divider.setStyleSheet(f"background: {css_color(P().divider)}; margin: 0 8px;")
            layout.addWidget(divider)
        for text, glyph in footer:
            self._add(layout, text, glyph)

    def _add(self, layout, text, glyph):
        item = NavItem(text, glyph)
        index = len(self.items)
        item.clicked.connect(lambda checked=False, i=index: self.select(i))
        layout.addWidget(item)
        self.items.append(item)

    def select(self, index):
        for i, item in enumerate(self.items):
            item.setChecked(i == index)
        self.current_changed.emit(index)


# Input controls ----------------------------------------------------------------

class ToggleSwitch(QAbstractButton):
    def __init__(self, checked=False, on_text="Вкл.", off_text="Откл.", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.on_text, self.off_text = on_text, off_text
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        width = max(QFontMetricsF(font("body")).horizontalAdvance(t) for t in (on_text, off_text)) if on_text else 0
        self.text_width = width + 12 if on_text else 0
        self.setFixedSize(round(self.text_width + 40), 32)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.text_width:
            painter.setFont(font("body"))
            painter.setPen(rgba(p.text))
            painter.drawText(QRectF(0, 0, self.text_width - 12, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                             self.on_text if self.isChecked() else self.off_text)
        track = QRectF(self.text_width + 0.5, 6.5, 39, 19)
        hover = self.underMouse()
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.accent_fill, .9 if hover else None))
            painter.drawRoundedRect(track, 9.5, 9.5)
            painter.setBrush(rgba(p.text_on_accent))
            knob = 14 if hover else 12
            painter.drawEllipse(QPointF(track.right() - 10, track.center().y()), knob / 2, knob / 2)
        else:
            painter.setPen(QPen(rgba(p.strong_stroke), 1))
            painter.setBrush(rgba(p.control_alt if not hover else p.subtle_hover))
            painter.drawRoundedRect(track, 9.5, 9.5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.text_secondary))
            knob = 14 if hover else 12
            painter.drawEllipse(QPointF(track.left() + 10, track.center().y()), knob / 2, knob / 2)


class CheckBox(QAbstractButton):
    """WinUI CheckBox, including the indeterminate state used by group headers."""

    def __init__(self, text="", state=Qt.CheckState.Unchecked, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.state = state
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self.toggle_state)
        width = 20 + (8 + QFontMetricsF(font("body")).horizontalAdvance(text) if text else 0)
        self.setFixedSize(round(width) + 2, 32)

    def toggle_state(self):
        self.state = Qt.CheckState.Unchecked if self.state == Qt.CheckState.Checked else Qt.CheckState.Checked
        self.update()

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(0.5, 6.5, 19, 19)
        if self.state == Qt.CheckState.Unchecked:
            painter.setPen(QPen(rgba(p.strong_stroke), 1))
            painter.setBrush(rgba(p.control_alt))
            painter.drawRoundedRect(box, 4, 4)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.accent_fill))
            painter.drawRoundedRect(box, 4, 4)
            if self.state == Qt.CheckState.Checked:
                pen = QPen(rgba(p.text_on_accent), 1.6)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                path = QPainterPath(QPointF(5.5, 16.5))
                path.lineTo(8.6, 19.5)
                path.lineTo(15, 12.8)
                painter.drawPath(path)
            else:
                painter.setBrush(rgba(p.text_on_accent))
                painter.drawRoundedRect(QRectF(5.5, 15.5, 9, 1.4), 0.7, 0.7)
        if self.text():
            painter.setFont(font("body"))
            painter.setPen(rgba(p.text))
            painter.drawText(QRectF(28, 0, self.width() - 28, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())


class SelectorBar(QWidget):
    """WinUI SelectorBar: text items with an accent pill under the selected one."""
    changed = Signal(int)

    def __init__(self, items, current=0, parent=None):
        super().__init__(parent)
        self.items, self.current = items, current
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rects = []
        x = 0
        metrics = QFontMetricsF(font("body_strong"))
        for text in items:
            width = metrics.horizontalAdvance(text) + 24
            self.rects.append(QRectF(x, 0, width, 40))
            x += width + 2
        self.setMinimumWidth(round(x))

    def mousePressEvent(self, event):
        for index, rect in enumerate(self.rects):
            if rect.contains(event.position()):
                self.current = index
                self.update()
                self.changed.emit(index)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for index, (text, rect) in enumerate(zip(self.items, self.rects)):
            selected = index == self.current
            painter.setFont(font("body_strong" if selected else "body"))
            painter.setPen(rgba(p.text if selected else p.text_secondary))
            painter.drawText(rect.adjusted(0, -2, 0, -2), Qt.AlignmentFlag.AlignCenter, text)
            if selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(rgba(p.accent_fill))
                painter.drawRoundedRect(QRectF(rect.center().x() - 8, rect.bottom() - 5, 16, 3), 1.5, 1.5)


# Status --------------------------------------------------------------------------

class InfoBar(Card):
    SEVERITY = {"info": ("info", "accent_fill", "attention_bg"), "success": ("checkmark_circle", "success", "success_bg"),
                "warning": ("warning", "caution", "caution_bg"), "error": ("error_circle", "critical", "critical_bg")}

    def __init__(self, title, message="", severity="info", action=None, closable=True, parent=None):
        super().__init__(4, parent=parent)
        self.severity = severity
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 8 if closable else 16, 10)
        row.setSpacing(12)
        glyph, color, _ = self.SEVERITY[severity]
        row.addWidget(Icon(glyph, 20, getattr(P(), color), True), 0, Qt.AlignmentFlag.AlignTop)
        texts = QHBoxLayout()
        texts.setSpacing(10)
        texts.addWidget(label(title, "body_strong"))
        if message:
            body = label(message, "body", wrap=True)
            body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            texts.addWidget(body, 1)
        row.addLayout(texts, 1)
        if action is not None:
            row.addWidget(action)
        if closable:
            close = button("", "subtle", "dismiss")
            close.setFixedSize(32, 32)
            row.addWidget(close)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 4)
        painter.fillPath(path, rgba(getattr(p, self.SEVERITY[self.severity][2])))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)


class StorageBar(QWidget):
    """A thick usage bar as on the Storage page of Windows Settings."""

    def __init__(self, segments, parent=None):
        super().__init__(parent)
        self.segments = segments  # [(fraction, color)]
        self.setFixedHeight(10)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        track = rounded(rect, rect.height() / 2)
        painter.fillPath(track, rgba(p.control_strong if not p.dark else "#33ffffff"))
        painter.setClipPath(track)
        x = rect.left()
        for fraction, color in self.segments:
            width = rect.width() * fraction
            painter.fillRect(QRectF(x, rect.top(), width, rect.height()), rgba(color))
            x += width
            painter.fillRect(QRectF(x, rect.top(), 2, rect.height()), rgba(p.base if p.dark else "#ffffff"))
            x += 2


class ProgressBar(QWidget):
    def __init__(self, value=0.0, parent=None):
        super().__init__(parent)
        self.value = value
        self.setFixedHeight(4)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.fillRect(QRectF(rect.left(), rect.center().y() - .5, rect.width(), 1), rgba(p.strong_stroke))
        painter.setBrush(rgba(p.accent_fill))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(rect.left(), rect.center().y() - 1.5, rect.width() * self.value, 3), 1.5, 1.5)


# Composite layouts ---------------------------------------------------------------

class SettingsCard(Card):
    """Toolkit SettingsCard: icon, header, description and a control on the right."""

    def __init__(self, glyph, header, description="", control=None, chevron=False, corners=(True, True, True, True),
                 secondary=False, indent=False, parent=None):
        super().__init__(4, secondary, corners, parent)
        self.setMinimumHeight(68 if description else 52)
        row = QHBoxLayout(self)
        row.setContentsMargins(58 if indent else 16, 10, 16, 10)
        row.setSpacing(16)
        if glyph:
            row.addWidget(Icon(glyph, 20, P().text), 0, Qt.AlignmentFlag.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addStretch()
        self.header = label(header, "body")
        texts.addWidget(self.header)
        if description:
            self.description = label(description, "caption", P().text_secondary, wrap=True)
            texts.addWidget(self.description)
        texts.addStretch()
        row.addLayout(texts, 1)
        if control is not None:
            if isinstance(control, QWidget):
                row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            else:
                row.addLayout(control)
        if chevron:
            name = "chevron_right" if chevron is True or chevron == "right" else "chevron_down"
            row.addWidget(Icon(name, 16, P().text, rotation=180 if chevron == "up" else 0), 0, Qt.AlignmentFlag.AlignVCenter)


class ExpanderGroup(QWidget):
    """A header card followed by attached rows, like an expanded SettingsExpander."""

    def __init__(self, header: QWidget, rows=(), parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        layout.addWidget(header)
        for row in rows:
            layout.addWidget(row)


def section_header(text):
    widget = label(text, "body_strong")
    widget.setContentsMargins(1, 22, 0, 6)
    return widget


def tag(text, color=None, fill=None):
    widget = QLabel(text)
    widget.setFont(font("caption", 12, 600))
    p = P()
    widget.setStyleSheet(f"color: {css_color(color or p.text_secondary)}; background: {css_color(fill or p.control)}; "
                         f"border: 1px solid {css_color(p.control_stroke)}; border-radius: 4px; padding: 1px 7px;")
    return widget


def hline():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {css_color(P().divider)}; border: none;")
    return line
