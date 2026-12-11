"""WinUI 3 (Fluent 2) design tokens for Qt: colors, type ramp, accent ramp and the style sheet.

Values follow WinUI's Common theme resources so that controls drawn here match
native WinUI 3 apps on Windows 11.
"""
from __future__ import annotations

from dataclasses import dataclass
import colorsys
import os
from pathlib import Path
import re
import tempfile

from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette

WINDOWS_BLUE = "#0078d4"  # Windows' default accent; on Windows the system accent is used.


def rgba(color: str | QColor, alpha: float | None = None) -> QColor:
    """'#AARRGGBB' (WinUI notation) or '#RRGGBB' with an optional alpha."""
    if isinstance(color, QColor):
        value = QColor(color)
    elif len(color) == 9:
        value = QColor(int(color[3:5], 16), int(color[5:7], 16), int(color[7:9], 16), int(color[1:3], 16))
    else:
        value = QColor(color)
    if alpha is not None:
        value.setAlphaF(alpha)
    return value


def css(color: QColor | str) -> str:
    color = rgba(color)
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alphaF():.3f})"


def accent_ramp(accent: str) -> dict[str, str]:
    """Light/dark variants of the accent, as Windows derives SystemAccentColorLight1..Dark3."""
    accent = accent.lower()
    if accent == WINDOWS_BLUE:
        return {"base": "#0078d4", "light1": "#0093f9", "light2": "#60cdff", "light3": "#99ebff",
                "dark1": "#005fb8", "dark2": "#004c87", "dark3": "#003d6b"}
    r, g, b = (int(accent[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, lightness, s = colorsys.rgb_to_hls(r, g, b)

    def shade(value):
        red, green, blue = colorsys.hls_to_rgb(h, max(0.0, min(1.0, value)), s)
        return "#" + "".join(f"{round(c * 255):02x}" for c in (red, green, blue))
    # Keep the ramp usable for very light or very dark accents: Light2 must stay light, Dark1 dark.
    return {"base": accent, "light1": shade(max(lightness + .10, .50)), "light2": shade(max(lightness + .22, .68)),
            "light3": shade(max(lightness + .32, .80)), "dark1": shade(min(lightness - .08, .38)),
            "dark2": shade(min(lightness - .16, .30)), "dark3": shade(min(lightness - .24, .22))}


def system_accent() -> str:
    """The Windows accent color, or Windows' default blue elsewhere."""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as key:
                value, _ = winreg.QueryValueEx(key, "AccentColor")  # 0xAABBGGRR
            return f"#{value & 0xff:02x}{(value >> 8) & 0xff:02x}{(value >> 16) & 0xff:02x}"
        except (OSError, ValueError, TypeError):
            pass
    return WINDOWS_BLUE


def system_dark() -> bool:
    """Whether apps should use the dark theme: Qt's color scheme, then the Windows setting."""
    application = QGuiApplication.instance()
    if application is not None:
        from PySide6.QtCore import Qt
        scheme = application.styleHints().colorScheme()
        if scheme != Qt.ColorScheme.Unknown:
            return scheme == Qt.ColorScheme.Dark
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        except OSError:
            pass
    return True


@dataclass(frozen=True)
class Palette:
    dark: bool
    accent: str
    text: str
    text_secondary: str
    text_tertiary: str
    text_disabled: str
    text_on_accent: str
    text_on_accent_disabled: str
    accent_fill: str
    accent_fill_hover: str
    accent_fill_pressed: str
    accent_fill_disabled: str
    accent_text: str
    control: str
    control_hover: str
    control_pressed: str
    control_disabled: str
    control_alt: str
    control_strong: str
    subtle_hover: str
    subtle_pressed: str
    card: str
    card_secondary: str
    card_stroke: str
    control_stroke: str
    control_stroke_bottom: str
    strong_stroke: str
    divider: str
    layer: str
    base: str
    flyout: str
    dialog: str
    dialog_footer: str
    smoke: str
    input_active: str
    success: str
    success_bg: str
    caution: str
    caution_bg: str
    critical: str
    critical_bg: str
    attention_bg: str


def palette(dark: bool = True, accent: str = WINDOWS_BLUE) -> Palette:
    ramp = accent_ramp(accent)
    if dark:
        return Palette(
            dark=True, accent=accent, text="#ffffff", text_secondary="#c5ffffff", text_tertiary="#87ffffff",
            text_disabled="#5dffffff", text_on_accent="#000000", text_on_accent_disabled="#87ffffff",
            accent_fill=ramp["light2"], accent_fill_hover=ramp["light2"],
            accent_fill_pressed=ramp["light2"], accent_fill_disabled="#28ffffff", accent_text=ramp["light3"],
            control="#0fffffff", control_hover="#15ffffff", control_pressed="#08ffffff", control_disabled="#0bffffff",
            control_alt="#19000000", control_strong="#8bffffff", subtle_hover="#0fffffff", subtle_pressed="#0affffff",
            card="#0dffffff", card_secondary="#08ffffff", card_stroke="#19000000", control_stroke="#12ffffff",
            control_stroke_bottom="#18ffffff", strong_stroke="#8bffffff", divider="#15ffffff", layer="#4c3a3a3a",
            base="#202020", flyout="#2c2c2c", dialog="#2b2b2b", dialog_footer="#202020", smoke="#4d000000",
            input_active="#b31e1e1e", success="#6ccb5f", success_bg="#393d1b", caution="#fce100", caution_bg="#433519",
            critical="#ff99a4", critical_bg="#442726", attention_bg="#08ffffff")
    return Palette(
        dark=False, accent=accent, text="#e4000000", text_secondary="#9e000000", text_tertiary="#72000000",
        text_disabled="#5c000000", text_on_accent="#ffffff", text_on_accent_disabled="#ffffff",
        accent_fill=ramp["dark1"], accent_fill_hover=ramp["dark1"], accent_fill_pressed=ramp["dark1"],
        accent_fill_disabled="#37000000", accent_text=ramp["dark2"],
        control="#b3ffffff", control_hover="#80f9f9f9", control_pressed="#4df9f9f9", control_disabled="#4df9f9f9",
        control_alt="#06000000", control_strong="#72000000", subtle_hover="#09000000", subtle_pressed="#06000000",
        card="#b3ffffff", card_secondary="#80f6f6f6", card_stroke="#0f000000", control_stroke="#0f000000",
        control_stroke_bottom="#29000000", strong_stroke="#72000000", divider="#0f000000", layer="#80ffffff",
        base="#f3f3f3", flyout="#f9f9f9", dialog="#ffffff", dialog_footer="#f3f3f3", smoke="#4d000000",
        input_active="#ffffffff", success="#0f7b0f", success_bg="#dff6dd", caution="#9d5d00", caution_bg="#fff4ce",
        critical="#c42b1c", critical_bg="#fde7e9", attention_bg="#80f6f6f6")


# Type ramp (px): Caption, Body, BodyStrong, BodyLarge, Subtitle, Title, TitleLarge, Display.
TYPE = {"caption": (12, 400), "body": (14, 400), "body_strong": (14, 600), "body_large": (18, 400),
        "subtitle": (20, 600), "title": (28, 600), "title_large": (40, 600), "display": (68, 600)}
FAMILIES = ["Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI", "Open Sans", "Noto Sans", "sans-serif"]
_scale = None


def font_scale() -> float:
    """Segoe UI is narrower than the stand-ins used off Windows; keep text sizes visually equal."""
    global _scale
    if _scale is None:
        installed = set(QFontDatabase.families())
        _scale = 1.0 if any(family in installed for family in FAMILIES[:3]) else 0.93
    return _scale


def font(style: str = "body", size: float | None = None, weight: int | None = None) -> QFont:
    base_size, base_weight = TYPE[style]
    result = QFont()
    families = list(FAMILIES)
    if style in ("subtitle", "title", "title_large", "display"):
        families.insert(0, "Segoe UI Variable Display")
    result.setFamilies(families)
    result.setPixelSize(round((size or base_size) * font_scale()))
    result.setWeight(QFont.Weight(weight or base_weight))
    result.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return result


def tinted_icon_file(name: str, color: str) -> str:
    """A tinted Fluent icon on disk: style sheets take images from files only."""
    color = rgba(color).name()
    target = Path(tempfile.gettempdir()) / f"getclean-{name}-{color[1:]}.svg"
    if not target.exists():
        source = Path(__file__).resolve().parent / "icons" / f"{name}.svg"
        try:
            temp = target.with_suffix(f".{os.getpid()}.tmp")
            temp.write_text(source.read_text(encoding="utf-8").replace("#212121", color), encoding="utf-8")
            temp.replace(target)
        except OSError:
            return ""
    return target.as_posix()


def qpalette(p: Palette) -> QPalette:
    """A QPalette for the few standard widgets that ignore style sheets (color picker, file dialog)."""
    result = QPalette()
    window, base = rgba(p.base), rgba("#2b2b2b" if p.dark else "#ffffff")
    text = rgba("#ffffff" if p.dark else "#1a1a1a")
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        result.setColor(group, QPalette.ColorRole.Window, window)
        result.setColor(group, QPalette.ColorRole.WindowText, text)
        result.setColor(group, QPalette.ColorRole.Base, base)
        result.setColor(group, QPalette.ColorRole.AlternateBase, window)
        result.setColor(group, QPalette.ColorRole.Text, text)
        result.setColor(group, QPalette.ColorRole.Button, base)
        result.setColor(group, QPalette.ColorRole.ButtonText, text)
        result.setColor(group, QPalette.ColorRole.Highlight, rgba(p.accent_fill))
        result.setColor(group, QPalette.ColorRole.HighlightedText, rgba(p.text_on_accent))
        result.setColor(group, QPalette.ColorRole.ToolTipBase, rgba(p.flyout))
        result.setColor(group, QPalette.ColorRole.ToolTipText, text)
        result.setColor(group, QPalette.ColorRole.PlaceholderText, rgba("#9a9a9a" if p.dark else "#707070"))
        result.setColor(group, QPalette.ColorRole.Link, rgba(p.accent_text))
    disabled = rgba("#787878" if p.dark else "#a0a0a0")
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        result.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    return result


def stylesheet(p: Palette) -> str:
    """Styles for standard Qt widgets, so they look like their WinUI counterparts."""
    chevron = tinted_icon_file("chevron_down_regular", p.text_secondary)
    check = tinted_icon_file("checkmark_regular", p.text_on_accent)
    tones = {"secondary": p.text_secondary, "tertiary": p.text_tertiary, "disabled": p.text_disabled,
             "accent": p.accent_text, "success": p.success, "caution": p.caution, "critical": p.critical,
             "on_accent": p.text_on_accent}
    tone_rules = "\n".join(f'QLabel[tone="{name}"] {{ color: {css(color)}; }}' for name, color in tones.items())
    menu_text = "#ffffff" if p.dark else "#e4000000"
    return f"""
    QMainWindow, QDialog {{ background: transparent; }}
    QWidget {{ color: {css(p.text)}; }}
    QLabel {{ background: transparent; color: {css(p.text)}; }}
    QLabel:disabled {{ color: {css(p.text_disabled)}; }}
    {tone_rules}
    QToolTip {{ color: {css(menu_text)}; background: {p.flyout}; border: 1px solid {css(p.card_stroke if p.dark else "#24000000")};
        border-radius: 4px; padding: 5px 8px; }}
    QPushButton {{ background: {css(p.control)}; color: {css(p.text)}; border: 1px solid {css(p.control_stroke)};
        border-bottom-color: {css(p.control_stroke_bottom)}; border-radius: 4px; padding: 5px 12px 6px 12px; min-height: 20px; }}
    QPushButton:hover {{ background: {css(p.control_hover)}; }}
    QPushButton:pressed {{ background: {css(p.control_pressed)}; color: {css(p.text_secondary)}; border-bottom-color: {css(p.control_stroke)}; }}
    QPushButton:disabled {{ background: {css(p.control_disabled)}; color: {css(p.text_disabled)}; border-color: {css(p.control_stroke)}; }}
    QPushButton:focus {{ outline: none; }}
    QPushButton[kind="accent"] {{ background: {css(p.accent_fill)}; color: {css(p.text_on_accent)}; border: 1px solid {css("#14ffffff")};
        border-bottom-color: {css("#24000000" if p.dark else "#66000000")}; }}
    QPushButton[kind="accent"]:hover {{ background: {css(rgba(p.accent_fill_hover, .9))}; }}
    QPushButton[kind="accent"]:pressed {{ background: {css(rgba(p.accent_fill_pressed, .8))}; color: {css(rgba(p.text_on_accent, .8))}; }}
    QPushButton[kind="accent"]:disabled {{ background: {css(p.accent_fill_disabled)}; color: {css(p.text_on_accent_disabled)}; border-color: transparent; }}
    QPushButton[kind="subtle"] {{ background: transparent; border-color: transparent; }}
    QPushButton[kind="subtle"]:hover {{ background: {css(p.subtle_hover)}; }}
    QPushButton[kind="subtle"]:pressed {{ background: {css(p.subtle_pressed)}; }}
    QPushButton[kind="subtle"]:disabled {{ background: transparent; }}
    QPushButton[kind="hyperlink"] {{ background: transparent; border-color: transparent; color: {css(p.accent_text)}; padding: 5px 8px; }}
    QPushButton[kind="hyperlink"]:hover {{ background: {css(p.subtle_hover)}; }}
    QPushButton[kind="pill"] {{ background: {css(p.control)}; color: {css(p.text_secondary)}; border-radius: 11px; padding: 1px 10px; min-height: 18px; }}
    QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit {{ background: {css(p.control)}; border: 1px solid {css(p.control_stroke)};
        border-bottom: 1px solid {css(p.strong_stroke)}; border-radius: 4px; padding: 5px 10px 6px 10px; min-height: 20px;
        selection-background-color: {css(p.accent_fill)}; selection-color: {css(p.text_on_accent)}; }}
    QLineEdit:hover, QSpinBox:hover, QComboBox:hover {{ background: {css(p.control_hover)}; }}
    QLineEdit:focus, QSpinBox:focus {{ background: {css(p.input_active)}; border-bottom: 2px solid {css(p.accent_fill)}; padding-bottom: 5px; }}
    QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {css(p.text_disabled)}; background: {css(p.control_disabled)}; }}
    QTextEdit, QPlainTextEdit {{ border-bottom: 1px solid {css(p.control_stroke)}; padding: 8px; }}
    QComboBox {{ border-bottom: 1px solid {css(p.control_stroke_bottom)}; padding-right: 30px; }}
    QComboBox::drop-down {{ border: none; width: 30px; }}
    QComboBox::down-arrow {{ image: url("{chevron}"); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {p.flyout}; color: {css(menu_text)}; border: 1px solid {css("#33000000" if p.dark else "#1f000000")};
        padding: 4px; outline: none; selection-background-color: {css(p.subtle_hover)}; selection-color: {css(menu_text)}; }}
    QComboBox QAbstractItemView::item {{ min-height: 32px; padding: 0 8px; border-radius: 4px; }}
    QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {{ background: {css(p.subtle_hover)}; }}
    QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
    QMenu {{ background: {p.flyout}; color: {css(menu_text)}; border: 1px solid {css("#33000000" if p.dark else "#1f000000")};
        border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 4px; background: transparent; }}
    QMenu::item:selected {{ background: {css(p.subtle_hover)}; }}
    QMenu::item:disabled {{ color: {css(p.text_disabled)}; }}
    QMenu::separator {{ height: 1px; background: {css(p.divider)}; margin: 4px 0; }}
    QListWidget {{ background: transparent; border: none; outline: none; }}
    QListWidget::item {{ padding: 8px 10px; border-radius: 4px; margin: 1px 0; }}
    QListWidget::item:hover {{ background: {css(p.subtle_hover)}; }}
    QListWidget::item:selected {{ background: {css(p.subtle_hover)}; color: {css(p.text)}; }}
    QTreeView, QListView {{ background: transparent; border: none; outline: none; }}
    QCheckBox {{ spacing: 8px; background: transparent; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {css(p.strong_stroke)}; border-radius: 4px; background: {css(p.control_alt)}; }}
    QCheckBox::indicator:checked {{ background: {css(p.accent_fill)}; border-color: {css(p.accent_fill)}; image: url("{check}"); }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QStackedWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px 4px 0; }}
    QScrollBar::handle:vertical {{ background: {css(p.control_strong)}; border-radius: 2px; min-height: 30px; margin: 0 2px; }}
    QScrollBar::handle:vertical:hover {{ margin: 0; border-radius: 3px; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 0 4px 2px 4px; }}
    QScrollBar::handle:horizontal {{ background: {css(p.control_strong)}; border-radius: 2px; min-width: 30px; margin: 2px 0; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QColorDialog {{ background: {p.dialog}; }}
    """


def valid_hex(value) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value))


__all__ = ["WINDOWS_BLUE", "Palette", "palette", "font", "stylesheet", "rgba", "css", "accent_ramp", "qpalette",
           "system_accent", "system_dark", "tinted_icon_file", "valid_hex"]
