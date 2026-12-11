"""WinUI 3 controls drawn with Qt: the parts of WinUI that Qt widgets do not look like by default.

Colors are read from the current palette at paint time, so a theme or accent change
only needs `set_palette`, a new style sheet and a repaint.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .theme import Palette, font, palette, rgba
from ..i18n import tr

ICONS = Path(__file__).resolve().parent / "icons"
_palette = palette(True)

# Text tones: label colors by meaning, resolved against the current palette.
TONES = {"primary": "text", "secondary": "text_secondary", "tertiary": "text_tertiary", "disabled": "text_disabled",
         "accent": "accent_text", "accent_fill": "accent_fill", "success": "success", "caution": "caution",
         "critical": "critical", "on_accent": "text_on_accent"}


def set_palette(value: Palette):
    global _palette
    _palette = value


def P() -> Palette:
    return _palette


def tone_color(tone: str | None) -> str:
    """A palette color by tone name; other values are taken as colors."""
    if not tone:
        return P().text
    return getattr(P(), TONES[tone]) if tone in TONES else tone


def screen_ratio() -> float:
    screen = QGuiApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0


@lru_cache(maxsize=512)
def _svg(name: str, filled: bool) -> str:
    return (ICONS / f"{name}_{'filled' if filled else 'regular'}.svg").read_text(encoding="utf-8")


@lru_cache(maxsize=2048)
def icon_pixmap(name: str, color: str, size: int = 16, filled: bool = False, ratio: float = 1.0) -> QPixmap:
    """A Fluent System Icon tinted with `color` ('#AARRGGBB' or '#RRGGBB')."""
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


def make_icon(glyph: str, color: str, size: int = 16, disabled: str | None = None) -> QIcon:
    ratio = max(screen_ratio(), 2.0)
    result = QIcon(icon_pixmap(glyph, color, size, False, ratio))
    if disabled:
        result.addPixmap(icon_pixmap(glyph, disabled, size, False, ratio), QIcon.Mode.Disabled)
    return result


def label(text="", style="body", tone=None, wrap=False):
    widget = QLabel(text)
    widget.setFont(font(style))
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    if tone and tone != "primary":
        widget.setProperty("tone", tone)
    return widget


def set_tone(widget: QLabel, tone: str | None):
    widget.setProperty("tone", tone or "")
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def button(text="", kind="", icon=None, callback=None):
    widget = QPushButton(text)
    widget.setFont(font("body"))
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind:
        widget.setProperty("kind", kind)
    if icon:
        widget.setProperty("glyph", icon)
        widget.setIconSize(QSize(16, 16))
        apply_button_icon(widget)
    if text == "" and icon:
        widget.setFixedSize(32, 32)
    if callback:
        widget.clicked.connect(callback)
    return widget


def apply_button_icon(widget: QPushButton):
    glyph = widget.property("glyph")
    if glyph:
        p = P()
        accent = widget.property("kind") == "accent"
        widget.setIcon(make_icon(glyph, p.text_on_accent if accent else p.text, 16,
                                 p.text_on_accent_disabled if accent else p.text_disabled))


def set_kind(widget: QPushButton, kind: str):
    widget.setProperty("kind", kind)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    apply_button_icon(widget)


def refresh_icons(root: QWidget):
    """Re-tint button icons after a palette change."""
    for widget in root.findChildren(QPushButton):
        apply_button_icon(widget)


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


def app_mark(size: int, ratio: float | None = None) -> QPixmap:
    """GetClean's mark: a white sparkle on an accent tile."""
    p = P()
    ratio = ratio or max(screen_ratio(), 2.0)
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(ratio)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    accent = QColor(p.accent)
    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0, accent.lighter(135))
    gradient.setColorAt(1, accent.darker(110))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(QRectF(0, 0, size, size), size * .25, size * .25)
    inner = round(size * .68)
    painter.drawPixmap(QPointF((size - inner) / 2, (size - inner) / 2), icon_pixmap("sparkle", "#ffffff", inner, True, ratio))
    painter.end()
    return pixmap


class Icon(QWidget):
    """A Fluent System Icon in a tone of the current palette."""

    def __init__(self, glyph, size=16, tone=None, filled=False, rotation=0, parent=None):
        super().__init__(parent)
        self.glyph, self.icon_size, self.tone, self.filled, self.rotation = glyph, size, tone, filled, rotation
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_glyph(self, glyph, tone=None):
        self.glyph = glyph
        if tone is not None:
            self.tone = tone
        self.update()

    def paintEvent(self, event):
        if not self.glyph:
            return
        color = tone_color(self.tone) if self.isEnabled() else P().text_disabled
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.rotation:
            painter.translate(self.width() / 2, self.height() / 2)
            painter.rotate(self.rotation)
            painter.translate(-self.width() / 2, -self.height() / 2)
        painter.drawPixmap(0, 0, icon_pixmap(self.glyph, color, self.icon_size, self.filled, self.devicePixelRatioF()))


class Tag(QLabel):
    """A small rounded badge: 'Опасно', 'Проверка', 'Выбор вручную'."""
    COLORS = {"neutral": ("text_secondary", "control", "control_stroke"), "critical": ("critical", "critical_bg", None),
              "caution": ("caution", "caution_bg", None), "success": ("success", "success_bg", None),
              "accent": ("text_on_accent", "accent_fill", None)}

    def __init__(self, text="", tone="neutral", parent=None):
        super().__init__(text, parent)
        self.tone = tone
        self.setFont(font("caption", 12, 600))
        self.setContentsMargins(8, 2, 8, 3)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_tone(self, tone):
        self.tone = tone
        self.update()

    def paintEvent(self, event):
        p = P()
        text, fill, stroke = self.COLORS.get(self.tone, self.COLORS["neutral"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        painter.setBrush(rgba(getattr(p, fill)))
        painter.setPen(QPen(rgba(getattr(p, stroke)), 1) if stroke else Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 4, 4)
        painter.setPen(rgba(getattr(p, text)))
        painter.setFont(self.font())
        painter.drawText(self.contentsRect(), Qt.AlignmentFlag.AlignCenter, self.text())


class HLine(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), rgba(P().divider))


def hline():
    return HLine()


def section_header(text):
    widget = label(text, "body_strong")
    widget.setContentsMargins(1, 22, 0, 6)
    return widget


def make_menu(parent=None) -> QMenu:
    """A MenuFlyout: rounded, with the flyout background."""
    menu = QMenu(parent)
    menu.setWindowFlags(menu.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    menu.setFont(font("body"))
    return menu


# Surfaces --------------------------------------------------------------------

class Layer(QWidget):
    """The content layer of a NavigationView: rounded top-left corner over the window backdrop."""

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, 8, 8), 8, (True, False, False, False))
        painter.fillPath(path, rgba(p.layer))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)


class Card(QFrame):
    clicked = Signal()

    def __init__(self, radius=4, secondary=False, corners=(True, True, True, True), parent=None):
        super().__init__(parent)
        self.radius, self.secondary, self.corners = radius, secondary, corners
        self.clickable = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def set_clickable(self, value=True):
        self.clickable = value
        self.setCursor(Qt.CursorShape.PointingHandCursor if value else Qt.CursorShape.ArrowCursor)

    def set_corners(self, corners):
        self.corners = corners
        self.update()

    def mouseReleaseEvent(self, event):
        if self.clickable and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius, self.corners)
        painter.fillPath(path, rgba(p.card_secondary if self.secondary else p.card))
        if self.clickable and self.underMouse() and self.isEnabled():
            painter.fillPath(path, rgba(p.subtle_hover))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)


# Navigation ------------------------------------------------------------------

KEYBOARD_REASONS = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason)


class KeyboardFocus:
    """WinUI draws the focus rectangle only when focus came from the keyboard."""

    key_focus = False

    def focusInEvent(self, event):
        self.key_focus = event.reason() in KEYBOARD_REASONS
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.key_focus = False
        super().focusOutEvent(event)

    def focus_visible(self):
        return self.hasFocus() and self.key_focus


class NavItem(KeyboardFocus, QAbstractButton):
    def __init__(self, text, glyph, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setAccessibleName(text)
        self.glyph = glyph
        self.badge = ""
        self.compact = False
        self.setCheckable(True)
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def set_badge(self, text):
        self.badge = text
        self.update()

    def set_compact(self, compact):
        self.compact = compact
        self.setToolTip(self.text() if compact else "")
        self.update()

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(4, 2, -4, -2)
        if self.isChecked() or self.underMouse():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.subtle_hover if self.isChecked() else p.subtle_pressed))
            painter.drawRoundedRect(rect, 4, 4)
        if self.focus_visible():
            painter.setPen(QPen(rgba(p.text), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(.75, .75, -.75, -.75), 4, 4)
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.accent_fill))
            painter.drawRoundedRect(QRectF(rect.left(), rect.center().y() - 8, 3, 16), 1.5, 1.5)
        painter.drawPixmap(QPointF(rect.left() + 12, rect.center().y() - 8),
                           icon_pixmap(self.glyph, p.text, 16, self.isChecked(), self.devicePixelRatioF()))
        if self.compact:
            if self.badge:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(rgba(p.accent_fill))
                painter.drawEllipse(QPointF(rect.left() + 28, rect.center().y() - 7), 3.5, 3.5)
            return
        painter.setFont(font("body"))
        painter.setPen(rgba(p.text))
        painter.drawText(rect.adjusted(44, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self.badge:
            painter.setFont(font("caption", 11, 600))
            width = max(18, QFontMetricsF(painter.font()).horizontalAdvance(self.badge) + 12)
            badge = QRectF(rect.right() - width - 8, rect.center().y() - 9, width, 18)
            painter.setBrush(rgba(p.accent_fill))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(badge, 9, 9)
            painter.setPen(rgba(p.text_on_accent))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.badge)


class NavigationView(QWidget):
    """Left pane of WinUI's NavigationView: expanded (with labels) or compact (icons only)."""
    current_changed = Signal(int)
    EXPANDED, COMPACT = 280, 56

    def __init__(self, items, footer=(), header: QWidget | None = None, parent=None):
        super().__init__(parent)
        self.setFixedWidth(self.EXPANDED)
        self.compact = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 8)
        layout.setSpacing(2)
        self.header = header
        if header is not None:
            layout.addWidget(header)
            layout.addSpacing(6)
        self.items: list[NavItem] = []
        for text, glyph in items:
            self._add(layout, text, glyph)
        layout.addStretch()
        if footer:
            layout.addWidget(hline())
            layout.addSpacing(2)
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

    def set_compact(self, compact):
        if compact == self.compact:
            return
        self.compact = compact
        self.setFixedWidth(self.COMPACT if compact else self.EXPANDED)
        for item in self.items:
            item.set_compact(compact)


# Input controls ----------------------------------------------------------------

class ToggleSwitch(KeyboardFocus, QAbstractButton):
    def __init__(self, checked=False, on_text=None, off_text=None, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        on_text = tr("Вкл.") if on_text is None else on_text
        off_text = tr("Откл.") if off_text is None else off_text
        self.on_text, self.off_text = on_text, off_text
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        metrics = QFontMetricsF(font("body"))
        self.text_width = (max(metrics.horizontalAdvance(t) for t in (on_text, off_text)) + 12) if on_text else 0
        self.setFixedSize(round(self.text_width + 40), 32)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        if self.text_width:
            painter.setFont(font("body"))
            painter.setPen(rgba(p.text if enabled else p.text_disabled))
            painter.drawText(QRectF(0, 0, self.text_width - 12, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                             self.on_text if self.isChecked() else self.off_text)
        track = QRectF(self.text_width + 0.5, 6.5, 39, 19)
        hover = self.underMouse() and enabled
        knob = 14 if hover else 12
        if self.focus_visible():
            painter.setPen(QPen(rgba(p.text), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(-3, -3, 3, 3), 12, 12)
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.accent_fill, .9 if hover else None) if enabled else rgba(p.accent_fill_disabled))
            painter.drawRoundedRect(track, 9.5, 9.5)
            painter.setBrush(rgba(p.text_on_accent if enabled else p.text_on_accent_disabled))
            painter.drawEllipse(QPointF(track.right() - 9.5, track.center().y()), knob / 2, knob / 2)
        else:
            painter.setPen(QPen(rgba(p.strong_stroke if enabled else p.text_disabled), 1))
            painter.setBrush(rgba(p.subtle_hover if hover else p.control_alt))
            painter.drawRoundedRect(track, 9.5, 9.5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.text_secondary if enabled else p.text_disabled))
            painter.drawEllipse(QPointF(track.left() + 9.5, track.center().y()), knob / 2, knob / 2)


def paint_check(painter: QPainter, box: QRectF, state: Qt.CheckState, enabled=True, hover=False):
    """WinUI CheckBox glyph: checked, unchecked or indeterminate."""
    p = P()
    if state == Qt.CheckState.Unchecked:
        painter.setPen(QPen(rgba(p.strong_stroke if enabled else p.text_disabled), 1))
        painter.setBrush(rgba(p.subtle_hover if hover else p.control_alt))
        painter.drawRoundedRect(box, 4, 4)
        return
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(rgba(p.accent_fill, .9 if hover else None) if enabled else rgba(p.accent_fill_disabled))
    painter.drawRoundedRect(box, 4, 4)
    mark = rgba(p.text_on_accent if enabled else p.text_on_accent_disabled)
    if state == Qt.CheckState.Checked:
        pen = QPen(mark, 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(box.left() + 5, box.top() + 10))
        path.lineTo(box.left() + 8.1, box.top() + 13)
        path.lineTo(box.left() + 14.5, box.top() + 6.3)
        painter.drawPath(path)
    else:
        painter.setBrush(mark)
        painter.drawRoundedRect(QRectF(box.left() + 5, box.center().y() - .7, box.width() - 10, 1.4), .7, .7)


class CheckBox(KeyboardFocus, QCheckBox):
    """WinUI CheckBox, including the indeterminate state."""

    def __init__(self, text="", checked=False, parent=None):
        super().__init__(text, parent)
        self.setChecked(checked)
        self.setFont(font("body"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self):
        width = 20 + (8 + QFontMetricsF(self.font()).horizontalAdvance(self.text()) if self.text() else 0)
        return QSize(round(width) + 2, 32)

    def minimumSizeHint(self):
        return QSize(22, 32)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(0.5, (self.height() - 20) / 2 + .5, 19, 19)
        paint_check(painter, box, self.checkState(), self.isEnabled(), self.underMouse())
        if self.focus_visible():
            painter.setPen(QPen(rgba(p.text), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.adjusted(-2.5, -2.5, 2.5, 2.5), 6, 6)
        if self.text():
            painter.setFont(self.font())
            painter.setPen(rgba(p.text if self.isEnabled() else p.text_disabled))
            painter.drawText(QRectF(28, 0, self.width() - 28, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, self.text())


class SelectorBar(QWidget):
    """WinUI SelectorBar: text items with an accent pill under the selected one."""
    changed = Signal(int)

    def __init__(self, items=(), current=0, parent=None):
        super().__init__(parent)
        self.setFixedHeight(40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setMouseTracking(True)
        self.items, self.current, self.rects, self.hover = [], 0, [], -1
        self.set_items(items, current)

    def set_items(self, items, current=0):
        self.items, self.current = list(items), current
        self.rects = []
        x = 0.0
        metrics = QFontMetricsF(font("body_strong"))
        for text in self.items:
            width = metrics.horizontalAdvance(text) + 24
            self.rects.append(QRectF(x, 0, width, 40))
            x += width + 2
        self.setMinimumWidth(min(round(x), 200))
        self.update()

    def mouseMoveEvent(self, event):
        hover = next((i for i, r in enumerate(self.rects) if r.contains(event.position())), -1)
        if hover != self.hover:
            self.hover = hover
            self.update()

    def leaveEvent(self, event):
        self.hover = -1
        self.update()

    def mousePressEvent(self, event):
        for index, rect in enumerate(self.rects):
            if rect.contains(event.position()) and index != self.current:
                self.current = index
                self.update()
                self.changed.emit(index)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for index, (text, rect) in enumerate(zip(self.items, self.rects)):
            selected = index == self.current
            if index == self.hover and not selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(rgba(p.subtle_hover))
                painter.drawRoundedRect(rect.adjusted(2, 4, -2, -4), 4, 4)
            painter.setFont(font("body_strong" if selected else "body"))
            painter.setPen(rgba(p.text if selected or index == self.hover else p.text_secondary))
            painter.drawText(rect.adjusted(0, -2, 0, -2), Qt.AlignmentFlag.AlignCenter, text)
            if selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(rgba(p.accent_fill))
                painter.drawRoundedRect(QRectF(rect.center().x() - 8, rect.bottom() - 5, 16, 3), 1.5, 1.5)


# Status --------------------------------------------------------------------------

class InfoBar(Card):
    SEVERITY = {"info": ("info", "accent_fill", "attention_bg"), "success": ("checkmark_circle", "success", "success_bg"),
                "warning": ("warning", "caution", "caution_bg"), "error": ("error_circle", "critical", "critical_bg")}

    def __init__(self, title="", message="", severity="info", action=None, closable=True, parent=None):
        super().__init__(4, parent=parent)
        self.severity = severity
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 8, 8 if closable else 16, 8)
        row.setSpacing(12)
        self.icon = Icon("", 20, None, True)
        holder = QVBoxLayout()
        holder.setContentsMargins(0, 6, 0, 0)
        holder.addWidget(self.icon)
        holder.addStretch()
        row.addLayout(holder)
        texts = QHBoxLayout()
        texts.setSpacing(10)
        self.title = label(title, "body_strong")
        self.title.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.title.setMinimumHeight(32)
        texts.addWidget(self.title, 0, Qt.AlignmentFlag.AlignTop)
        self.message = label(message, "body", wrap=True)
        self.message.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.message.setMinimumHeight(32)
        self.message.setMinimumWidth(1)
        texts.addWidget(self.message, 1)
        row.addLayout(texts, 1)
        if action is not None:
            row.addWidget(action, 0, Qt.AlignmentFlag.AlignTop)
        self.close_button = None
        if closable:
            self.close_button = button("", "subtle", "dismiss", self.hide)
            self.close_button.setToolTip(tr("Закрыть"))
            self.close_button.setAccessibleName(tr("Закрыть"))
            row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        self.set(title, message, severity)

    def set(self, title=None, message=None, severity=None):
        if title is not None:
            self.title.setText(title)
            self.title.setVisible(bool(title))
        if message is not None:
            self.message.setText(message)
        if severity is not None:
            self.severity = severity
            glyph, color, _ = self.SEVERITY[severity]
            self.icon.set_glyph(glyph, color)
        self.update()

    def setText(self, message):
        """Like QLabel.setText: shows the bar with a new message."""
        self.set(message=message)
        self.show()

    def text(self):
        return self.message.text()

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

    def __init__(self, segments=(), parent=None):
        super().__init__(parent)
        self.segments = list(segments)  # [(fraction, tone or color)]
        self.setFixedHeight(10)

    def set_segments(self, segments):
        self.segments = list(segments)
        self.update()

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.setClipPath(rounded(rect, rect.height() / 2))
        x = rect.left()
        for fraction, color in self.segments:
            width = rect.width() * max(0.0, min(1.0, fraction))
            if width < 1:
                continue
            painter.fillRect(QRectF(x, rect.top(), width, rect.height()), rgba(tone_color(color)))
            x += width + 2  # A gap shows the card between segments.
        if x < rect.right():
            painter.fillRect(QRectF(x, rect.top(), rect.right() - x, rect.height()), rgba("#33ffffff" if p.dark else "#1f000000"))


class ProgressBar(QWidget):
    """WinUI ProgressBar; a maximum of 0 makes it indeterminate, as with QProgressBar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(4)
        self._minimum, self._maximum, self._value = 0, 100, 0
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.step)

    def setRange(self, minimum, maximum):
        self._minimum, self._maximum = minimum, maximum
        self.sync_timer()
        self.update()

    def setValue(self, value):
        self._value = value
        self.update()

    def value(self):
        return self._value

    def maximum(self):
        return self._maximum

    def minimum(self):
        return self._minimum

    def sync_timer(self):
        if self.isVisible() and self._maximum == self._minimum:
            self.timer.start()
        else:
            self.timer.stop()

    def showEvent(self, event):
        self.sync_timer()
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def step(self):
        self.phase = (self.phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        y = rect.center().y()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(rgba(p.accent_fill))
        if self._maximum == self._minimum:
            width = rect.width() * 0.4
            left = -width + (rect.width() + width) * self.phase
            bar = QRectF(left, y - 1.5, width, 3).intersected(rect)
            painter.drawRoundedRect(bar, 1.5, 1.5)
            return
        painter.fillRect(QRectF(rect.left(), y - .5, rect.width(), 1), rgba(p.strong_stroke))
        span = max(1, self._maximum - self._minimum)
        fraction = max(0.0, min(1.0, (self._value - self._minimum) / span))
        painter.drawRoundedRect(QRectF(rect.left(), y - 1.5, rect.width() * fraction, 3), 1.5, 1.5)


# Composite layouts ---------------------------------------------------------------

class SettingsCard(Card):
    """Toolkit SettingsCard: icon, header, description and controls on the right."""

    def __init__(self, glyph, header, description="", control=None, chevron=False, corners=(True, True, True, True),
                 secondary=False, indent=False, parent=None):
        super().__init__(4, secondary, corners, parent)
        self.setMinimumHeight(68 if description else 52)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(58 if indent else 16, 10, 16, 10)
        self.row.setSpacing(16)
        self.icon = None
        if glyph:
            self.icon = Icon(glyph, 20)
            self.row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addStretch()
        self.header = label(header, "body", wrap=True)
        texts.addWidget(self.header)
        self.description = label(description, "caption", "secondary", wrap=True)
        self.description.setMinimumWidth(1)
        self.description.setVisible(bool(description))
        texts.addWidget(self.description)
        texts.addStretch()
        self.row.addLayout(texts, 1)
        self.controls = QHBoxLayout()
        self.controls.setSpacing(8)
        self.row.addLayout(self.controls)
        if control is not None:
            self.add_control(control)
        self.chevron = None
        if chevron:
            rotation = {"up": 180, "right": 0, True: 0, "down": 0}[chevron]
            self.chevron = Icon("chevron_right" if chevron in (True, "right") else "chevron_down", 16, rotation=rotation)
            self.row.addWidget(self.chevron, 0, Qt.AlignmentFlag.AlignVCenter)

    def add_control(self, control):
        if isinstance(control, QWidget):
            self.controls.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.controls.addLayout(control)

    def set_description(self, text):
        self.description.setText(text)
        self.description.setVisible(bool(text))


class Expander(QWidget):
    """SettingsExpander: a header card that shows attached rows when expanded."""
    toggled = Signal(bool)

    def __init__(self, glyph, header, description="", control=None, expanded=False, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        self.card = SettingsCard(glyph, header, description, control, chevron="down")
        self.card.set_clickable()
        self.card.clicked.connect(lambda: self.set_expanded(not self.expanded))
        layout.addWidget(self.card)
        self.content = QWidget()
        self.rows_layout = QVBoxLayout(self.content)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(1)
        layout.addWidget(self.content)
        self.rows: list[Card] = []
        self.expanded = None
        self.set_expanded(expanded)

    def add_row(self, widget: QWidget, padded=True) -> Card:
        if isinstance(widget, Card):
            row = widget
            row.secondary = True
        else:
            row = Card(4, True)
            inner = QVBoxLayout(row)
            inner.setContentsMargins(*((58, 12, 16, 12) if padded else (0, 0, 0, 0)))
            inner.addWidget(widget)
        self.rows_layout.addWidget(row)
        self.rows.append(row)
        self.update_corners()
        return row

    def set_expanded(self, expanded):
        if expanded == self.expanded:
            return
        self.expanded = expanded
        self.content.setVisible(expanded)
        if self.card.chevron is not None:
            self.card.chevron.rotation = 180 if expanded else 0
            self.card.chevron.update()
        self.update_corners()
        self.toggled.emit(expanded)

    def update_corners(self):
        open_rows = self.expanded and self.rows
        self.card.set_corners((True, True, not open_rows, not open_rows))
        for index, row in enumerate(self.rows):
            last = index == len(self.rows) - 1
            row.set_corners((False, False, last, last))


# Popups --------------------------------------------------------------------------

class Flyout(QFrame):
    """A light-dismiss Flyout anchored below a button."""
    SHADOW = 12

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(self.SHADOW, self.SHADOW - 4, self.SHADOW, self.SHADOW + 4)
        self.body_widget = QWidget()
        self.body = QVBoxLayout(self.body_widget)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(4)
        outer.addWidget(self.body_widget)

    def show_below(self, anchor: QWidget):
        self.adjustSize()
        point = anchor.mapToGlobal(QPoint(0, anchor.height() + 4)) - QPoint(self.SHADOW, self.SHADOW - 4)
        screen = anchor.screen().availableGeometry() if anchor.screen() else None
        if screen is not None:
            point.setX(max(screen.left(), min(point.x(), screen.right() - self.width())))
            if point.y() + self.height() > screen.bottom():
                point.setY(anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 4 + self.SHADOW)
        self.move(point)
        self.show()

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface = QRectF(self.body_widget.geometry())
        paint_shadow(painter, surface, 8, self.SHADOW, .28 if p.dark else .14)
        painter.setPen(QPen(rgba("#33000000" if p.dark else "#1f000000"), 1))
        painter.setBrush(rgba(p.flyout))
        painter.drawRoundedRect(surface.adjusted(.5, .5, -.5, -.5), 8, 8)


def paint_shadow(painter: QPainter, rect: QRectF, radius: float, depth: int, strength: float):
    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)
    for step in range(depth, 0, -1):
        shade = QColor(0, 0, 0)
        shade.setAlphaF(strength * (1 - step / depth) ** 2 / depth * 2.2)
        painter.setBrush(shade)
        painter.drawRoundedRect(rect.adjusted(-step, -step * .5, step, step * 1.3), radius + step, radius + step)
    painter.restore()


class Smoke(QWidget):
    """The dimming layer under a ContentDialog."""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self.setGeometry(window.rect())
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), rgba(P().smoke))


class ContentDialog(QDialog):
    """WinUI ContentDialog: a centered surface over a dimmed window, with a button band at the bottom."""
    SHADOW = 28

    def __init__(self, parent=None, title="", width=440):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(title)
        self.smoke = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(self.SHADOW, self.SHADOW - 8, self.SHADOW, self.SHADOW + 8)
        outer.setSpacing(0)
        self.content = QWidget()
        self.body = QVBoxLayout(self.content)
        self.body.setContentsMargins(24, 24, 24, 24)
        self.body.setSpacing(12)
        self.title_label = label(title, "subtitle", wrap=True)
        self.title_label.setVisible(bool(title))
        self.body.addWidget(self.title_label)
        outer.addWidget(self.content, 1)
        self.footer = QWidget()
        self.buttons = QHBoxLayout(self.footer)
        self.buttons.setContentsMargins(24, 24, 24, 24)
        self.buttons.setSpacing(8)
        outer.addWidget(self.footer)
        self.content.setMinimumWidth(width)

    def add_button(self, text, callback=None, kind="", icon=None) -> QPushButton:
        widget = button(text, kind, icon, callback)
        widget.setMinimumWidth(96)
        self.buttons.addWidget(widget, 1)
        return widget

    def showEvent(self, event):
        super().showEvent(event)
        host = self.parentWidget().window() if self.parentWidget() else None
        if host is not None and host is not self:
            if self.smoke is None and isinstance(host, QWidget) and not isinstance(host, QDialog):
                self.smoke = Smoke(host)
            if self.smoke is not None:
                self.smoke.setGeometry(host.rect())
                self.smoke.show()
                self.smoke.raise_()
            self.adjustSize()
            center = host.geometry().center()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)

    def hideEvent(self, event):
        if self.smoke is not None:
            self.smoke.hide()
        super().hideEvent(event)

    def done(self, result):
        if self.smoke is not None:
            self.smoke.hide()
        super().done(result)

    def paintEvent(self, event):
        p = P()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        surface = QRectF(self.content.geometry().united(self.footer.geometry()))
        paint_shadow(painter, surface, 8, self.SHADOW, .45 if p.dark else .22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(rgba(p.dialog))
        painter.drawPath(rounded(surface, 8))
        footer = QRectF(self.footer.geometry())
        painter.setBrush(rgba(p.dialog_footer))
        painter.drawPath(rounded(footer, 8, (False, False, True, True)))
        painter.fillRect(QRectF(footer.left(), footer.top(), footer.width(), 1), rgba(p.card_stroke if p.dark else "#0f000000"))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rgba("#33757575" if p.dark else "#1f000000"), 1))
        painter.drawPath(rounded(surface.adjusted(.5, .5, -.5, -.5), 8))


__all__ = ["P", "set_palette", "tone_color", "icon_pixmap", "make_icon", "label", "set_tone", "button", "set_kind",
           "refresh_icons", "rounded", "app_mark", "Icon", "Tag", "HLine", "hline", "section_header", "make_menu", "Layer",
           "Card", "NavItem", "NavigationView", "ToggleSwitch", "CheckBox", "paint_check", "SelectorBar", "InfoBar",
           "StorageBar", "ProgressBar", "SettingsCard", "Expander", "Flyout", "ContentDialog"]
