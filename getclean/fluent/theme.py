"""WinUI 3 (Fluent 2) design tokens for Qt: colors, type ramp, accent ramp and the style sheet.

Values follow WinUI's Common theme resources so that controls drawn here match
native WinUI 3 apps on Windows 11.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import colorsys
import os
import re

from PySide6.QtGui import QColor, QFont, QFontDatabase

DEFAULT_ACCENT = "#0078d4"  # Windows default blue; on Windows the system accent is used.


def rgba(color: str, alpha: float | None = None) -> QColor:
    """'#AARRGGBB' (WinUI notation) or '#RRGGBB' with an optional alpha."""
    value = QColor()
    if len(color) == 9:
        value.setRgb(int(color[3:5], 16), int(color[5:7], 16), int(color[7:9], 16), int(color[1:3], 16))
    else:
        value = QColor(color)
    if alpha is not None:
        value.setAlphaF(alpha)
    return value


def css(color: QColor | str) -> str:
    color = rgba(color) if isinstance(color, str) else color
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {color.alphaF():.3f})"


def accent_ramp(accent: str) -> dict[str, str]:
    """Light/dark variants of the accent, as Windows derives SystemAccentColorLight1..Dark3."""
    accent = accent.lower()
    if accent == DEFAULT_ACCENT:
        return {"base": "#0078d4", "light1": "#0093f9", "light2": "#60cdff", "light3": "#99ebff",
                "dark1": "#005fb8", "dark2": "#004c87", "dark3": "#003d6b"}
    r, g, b = (int(accent[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)

    def shade(lightness):
        red, green, blue = colorsys.hls_to_rgb(h, max(0.0, min(1.0, lightness)), s)
        return "#" + "".join(f"{round(c * 255):02x}" for c in (red, green, blue))
    return {"base": accent, "light1": shade(l + .10), "light2": shade(l + .22), "light3": shade(l + .32),
            "dark1": shade(l - .08), "dark2": shade(l - .16), "dark3": shade(l - .24)}


def system_accent() -> str:
    """The Windows accent color, or the default blue elsewhere."""
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as key:
                value, _ = winreg.QueryValueEx(key, "AccentColor")  # 0xAABBGGRR
            return f"#{value & 0xff:02x}{(value >> 8) & 0xff:02x}{(value >> 16) & 0xff:02x}"
        except (OSError, ValueError, TypeError):
            pass
    return DEFAULT_ACCENT


def system_dark() -> bool:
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
    accent_fill: str
    accent_fill_hover: str
    accent_text: str
    control: str
    control_hover: str
    control_pressed: str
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
    mica_tint: str
    input_active: str
    success: str
    success_bg: str
    caution: str
    caution_bg: str
    critical: str
    critical_bg: str
    attention_bg: str


def palette(dark: bool = True, accent: str = DEFAULT_ACCENT) -> Palette:
    ramp = accent_ramp(accent)
    if dark:
        return Palette(
            True, accent, "#ffffff", "#c5ffffff", "#87ffffff", "#5dffffff", "#000000",
            ramp["light2"], ramp["light2"] + "", ramp["light3"],
            "#0fffffff", "#15ffffff", "#08ffffff", "#19000000", "#8bffffff", "#0fffffff", "#0affffff",
            "#0dffffff", "#08ffffff", "#19000000", "#12ffffff", "#18ffffff", "#8bffffff", "#15ffffff",
            "#4c3a3a3a", "#202020", "#1b1e24", "#b31e1e1e",
            "#6ccb5f", "#393d1b", "#fce100", "#433519", "#ff99a4", "#442726", "#08ffffff")
    return Palette(
        False, accent, "#e4000000", "#9e000000", "#72000000", "#5c000000", "#ffffff",
        ramp["dark1"], ramp["dark1"], ramp["dark2"],
        "#b3ffffff", "#80f9f9f9", "#4df9f9f9", "#06000000", "#72000000", "#09000000", "#06000000",
        "#b3ffffff", "#80f6f6f6", "#0f000000", "#0f000000", "#29000000", "#72000000", "#0f000000",
        "#80ffffff", "#f3f3f3", "#eaeef5", "#ffffffff",
        "#0f7b0f", "#dff6dd", "#9d5d00", "#fff4ce", "#c42b1c", "#fde7e9", "#80f6f6f6")


# Type ramp (px): Caption, Body, BodyStrong, Subtitle, Title, TitleLarge, Display.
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


def chevron_file(p: Palette) -> str:
    """A tinted chevron for QComboBox: style sheets take images from files only."""
    import tempfile
    from pathlib import Path
    color = rgba(p.text_secondary).name()
    target = Path(tempfile.gettempdir()) / f"getclean-chevron-{color[1:]}.svg"
    if not target.exists():
        source = Path(__file__).resolve().parent / "icons" / "chevron_down_regular.svg"
        target.write_text(source.read_text(encoding="utf-8").replace("#212121", color), encoding="utf-8")
    return target.as_posix()


def stylesheet(p: Palette) -> str:
    """Base styles for standard Qt widgets: buttons, text boxes, combo boxes, scroll bars."""
    return f"""
    QWidget {{ color: {css(p.text)}; }}
    QLabel {{ background: transparent; }}
    QToolTip {{ color: {css(p.text)}; background: {"#2c2c2c" if p.dark else "#f9f9f9"}; border: 1px solid {css(p.card_stroke)}; padding: 6px 8px; }}
    QPushButton {{ background: {css(p.control)}; color: {css(p.text)}; border: 1px solid {css(p.control_stroke)};
        border-bottom-color: {css(p.control_stroke_bottom)}; border-radius: 4px; padding: 5px 12px 6px 12px; min-height: 20px; }}
    QPushButton:hover {{ background: {css(p.control_hover)}; }}
    QPushButton:pressed {{ background: {css(p.control_pressed)}; color: {css(p.text_secondary)}; }}
    QPushButton:disabled {{ color: {css(p.text_disabled)}; }}
    QPushButton[kind="accent"] {{ background: {css(p.accent_fill)}; color: {css(p.text_on_accent)}; border: 1px solid {css("#14ffffff" if p.dark else "#14ffffff")};
        border-bottom-color: {css("#24000000" if p.dark else "#66000000")}; }}
    QPushButton[kind="accent"]:hover {{ background: {css(rgba(p.accent_fill, .9))}; }}
    QPushButton[kind="accent"]:pressed {{ background: {css(rgba(p.accent_fill, .8))}; color: {css(rgba(p.text_on_accent, .8))}; }}
    QPushButton[kind="subtle"] {{ background: transparent; border-color: transparent; }}
    QPushButton[kind="subtle"]:hover {{ background: {css(p.subtle_hover)}; }}
    QPushButton[kind="hyperlink"] {{ background: transparent; border-color: transparent; color: {css(p.accent_text)}; padding: 5px 8px; }}
    QLineEdit, QComboBox, QSpinBox {{ background: {css(p.control)}; border: 1px solid {css(p.control_stroke)};
        border-bottom: 1px solid {css(p.strong_stroke)}; border-radius: 4px; padding: 5px 10px 6px 10px; min-height: 20px;
        selection-background-color: {css(p.accent_fill)}; selection-color: {css(p.text_on_accent)}; }}
    QLineEdit:focus {{ background: {css(p.input_active)}; border-bottom: 2px solid {css(p.accent_fill)}; padding-bottom: 5px; }}
    QComboBox {{ border-bottom: 1px solid {css(p.control_stroke_bottom)}; padding-right: 30px; }}
    QComboBox::drop-down {{ border: none; width: 30px; }}
    QComboBox::down-arrow {{ image: url("{chevron_file(p)}"); width: 12px; height: 12px; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 6px; margin: 4px 2px; }}
    QScrollBar::handle:vertical {{ background: {css(p.strong_stroke)}; border-radius: 1px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """


def with_accent(p: Palette, accent: str) -> Palette:
    return palette(p.dark, accent) if re.fullmatch(r"#[0-9a-fA-F]{6}", accent) else p


__all__ = ["DEFAULT_ACCENT", "Palette", "palette", "font", "stylesheet", "rgba", "css", "accent_ramp",
           "system_accent", "system_dark", "with_accent", "replace"]
