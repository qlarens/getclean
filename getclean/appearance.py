"""Theme and accent settings, and the accent color dialog."""
from __future__ import annotations

import re

from .i18n import tr

DEFAULT_ACCENT = "system"     # The Windows accent color.
LEGACY_ACCENT = "#9584ff"     # GetClean 1.3.0's default; it was stored with any saved settings.
THEMES = {"system": "Как в системе", "light": "Светлая", "dark": "Тёмная"}

# The accent colors offered by Windows Settings → Personalization → Colors.
WINDOWS_ACCENTS = [
    "#ffb900", "#ff8c00", "#f7630c", "#ca5010", "#da3b01", "#ef6950", "#d13438", "#ff4343",
    "#e74856", "#e81123", "#ea005e", "#c30052", "#e3008c", "#bf0077", "#c239b3", "#9a0089",
    "#0078d4", "#0063b1", "#8e8cd8", "#6b69d6", "#8764b8", "#744da9", "#b146c2", "#881798",
    "#0099bc", "#2d7d9a", "#00b7c3", "#038387", "#00b294", "#018574", "#00cc6a", "#10893e",
    "#7a7574", "#5d5a58", "#68768a", "#515c6b", "#567c73", "#486860", "#498205", "#107c10",
    "#767676", "#4c4a48", "#69797e", "#4a5459", "#647c64", "#525e54", "#847545", "#7e735f",
]


def normalize_accent(value) -> str:
    if value == "system":
        return "system"
    return value.lower() if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else DEFAULT_ACCENT


def normalize_theme(value) -> str:
    return value if value in THEMES else "system"


def accent_color(setting: str) -> str:
    """The color an accent setting stands for."""
    setting = normalize_accent(setting)
    if setting == "system":
        from .fluent.theme import system_accent
        return system_accent()
    return setting


def make_accent_dialog(current, parent=None):
    # Settings validation must stay usable by the cleanup engine without loading Qt.
    from PySide6.QtCore import QRectF, QRegularExpression, Qt, Signal
    from PySide6.QtGui import QColor, QPainter, QPen, QRegularExpressionValidator
    from PySide6.QtWidgets import QAbstractButton, QColorDialog, QGridLayout, QHBoxLayout, QLineEdit
    from .fluent.controls import ContentDialog, P, SettingsCard, button, label
    from .fluent.theme import font, rgba

    class Swatch(QAbstractButton):
        def __init__(self, color):
            super().__init__()
            self.color = color
            self.selected = False
            self.setFixedSize(40, 40)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(color.upper())
            self.setAccessibleName(tr("Цвет ") + color.upper())
            self.setAttribute(Qt.WidgetAttribute.WA_Hover)

        def paintEvent(self, event):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(self.rect()).adjusted(4, 4, -4, -4)
            if self.selected or self.hasFocus():
                painter.setPen(QPen(rgba(P().text), 2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 6, 6)
            elif self.underMouse():
                rect.adjust(-1, -1, 1, 1)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.color))
            painter.drawRoundedRect(rect, 4, 4)

    class AccentDialog(ContentDialog):
        color_changed = Signal(str)

        def set_color(self, color):
            self.color = normalize_accent(color)
            resolved = accent_color(self.color)
            self.hex_input.setText(resolved.upper())
            self.save_button.setEnabled(True)
            for swatch_color, swatch in self.swatches:
                swatch.selected = self.color != "system" and swatch_color == self.color
                swatch.update()
            system = self.color == "system"
            self.reset_button.setEnabled(not system)
            self.reset_button.setText(tr("Используется") if system else tr("Использовать"))
            self.system_card.set_description(tr("Цвет из параметров Windows · {0}", accent_color('system').upper()))
            self.color_changed.emit(self.color)

        def edit_hex(self, text):
            valid = bool(re.fullmatch(r"#[0-9a-fA-F]{6}", text))
            self.save_button.setEnabled(valid)
            if valid:
                self.set_color(text)

        def choose_custom(self):
            chosen = QColorDialog.getColor(QColor(accent_color(self.color)), self, tr("Свой цвет акцента"),
                                           QColorDialog.ColorDialogOption.DontUseNativeDialog)
            if chosen.isValid():
                self.set_color(chosen.name())

    dialog = AccentDialog(parent, tr("Цвет акцента"), 400)
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.body.addWidget(label(tr("Изменения видны сразу. Сохраните понравившийся цвет."), "body", "secondary", True))
    dialog.reset_button = button(tr("Использовать"), callback=lambda: dialog.set_color(DEFAULT_ACCENT))
    dialog.system_card = SettingsCard("desktop", tr("Цвет Windows"), " ", dialog.reset_button)
    dialog.body.addWidget(dialog.system_card)
    dialog.body.addSpacing(4)
    dialog.body.addWidget(label(tr("Цвета Windows"), "body_strong"))
    grid = QGridLayout()
    grid.setSpacing(2)
    dialog.swatches = []
    for index, color in enumerate(WINDOWS_ACCENTS):
        swatch = Swatch(color)
        swatch.clicked.connect(lambda checked=False, c=color: dialog.set_color(c))
        grid.addWidget(swatch, index // 8, index % 8)
        dialog.swatches.append((color, swatch))
    dialog.body.addLayout(grid)
    dialog.body.addSpacing(4)
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addWidget(label("HEX", "body", "secondary"))
    dialog.hex_input = QLineEdit()
    dialog.hex_input.setFont(font("body"))
    dialog.hex_input.setAccessibleName(tr("Цвет в формате HEX"))
    dialog.hex_input.setMaxLength(7)
    dialog.hex_input.setValidator(QRegularExpressionValidator(QRegularExpression("#[0-9a-fA-F]{0,6}")))
    dialog.hex_input.textEdited.connect(dialog.edit_hex)
    row.addWidget(dialog.hex_input, 1)
    row.addWidget(button(tr("Свой цвет…"), callback=dialog.choose_custom))
    dialog.body.addLayout(row)
    dialog.save_button = dialog.add_button(tr("Сохранить"), dialog.accept, "accent")
    dialog.save_button.setDefault(True)
    dialog.cancel_button = dialog.add_button(tr("Отмена"), dialog.reject)
    dialog.set_color(current)
    return dialog
