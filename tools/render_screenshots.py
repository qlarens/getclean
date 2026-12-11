"""Render README screenshots of GetClean with sample data; nothing is scanned or deleted.

    python tools/render_screenshots.py                     # docs/screenshots/*.webp, English, dark and light
    python tools/render_screenshots.py --language ru --theme dark --pages home,cleanup

The window is drawn over a sample desktop with the acrylic backdrop and a Windows 11
style title bar, as it appears on Windows 11.
"""
from __future__ import annotations

import argparse
from collections import namedtuple
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import random
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFontDatabase, QPainter, QPainterPath, QPixmap, QRadialGradient  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from getclean import __version__  # noqa: E402
import getclean.app as app_module  # noqa: E402
from getclean.fluent import backdrop  # noqa: E402
from getclean.fluent import controls as ui  # noqa: E402
from getclean.fluent.theme import font, rgba  # noqa: E402
from getclean.i18n import set_language, tr  # noqa: E402
from getclean.models import Finding, ScanResult  # noqa: E402
from getclean.storage import Storage  # noqa: E402

PAGES = {"home": 0, "cleanup": 1, "leftovers": 2, "disk": 3, "history": 4, "settings": 5}
GB = 1024 ** 3
MB = 1024 ** 2
PROFILE = r"C:\Users\User\AppData"
TITLE_BAR = 32


def files(category, label, root, count, total, names, generator):
    """`count` sample files under `root` that add up to about `total` bytes."""
    weights = [generator.paretovariate(1.3) for _ in range(count)]
    scale = total / sum(weights)
    return [Finding(category, label, f"{root}\\{names(i)}", max(1, int(w * scale)), root=root,
                    details=tr("Кэш или временный файл · без восстановления")) for i, w in enumerate(weights)]


def sample_scan() -> ScanResult:
    generator = random.Random(7)
    local = PROFILE + r"\Local"
    cache = lambda i: f"Cache_Data\\f_{i:06x}"  # noqa: E731
    findings = []
    for category, label, root, count, total, names in [
        ("browsers", "Google Chrome · Default", local + r"\Google\Chrome\User Data\Default\Cache", 2104, 842 * MB, cache),
        ("browsers", "Microsoft Edge · Default", local + r"\Microsoft\Edge\User Data\Default\Code Cache", 1186, 318 * MB, lambda i: f"js\\{i:016x}_0"),
        ("browsers", "Firefox · default-release", local + r"\Mozilla\Firefox\Profiles\x1y2z3.default-release\cache2", 806, 124 * MB, lambda i: f"entries\\{i:040X}"),
        ("browsers", tr("Яндекс Браузер") + " · Default", local + r"\Yandex\YandexBrowser\User Data\Default\GPUCache", 222, 56 * MB, lambda i: f"data_{i}"),
        ("apps", "Telegram Desktop", PROFILE + r"\Roaming\Telegram Desktop\tdata\user_data\cache", 1210, 486 * MB, lambda i: f"{i % 16:x}\\{i:08x}"),
        ("apps", "Visual Studio Code", PROFILE + r"\Roaming\Code\Cache\Cache_Data", 941, 302 * MB, cache),
        ("apps", "Spotify", local + r"\Spotify\Data", 532, 228 * MB, lambda i: f"{i % 256:02x}\\{i:032x}.file"),
        ("apps", "Discord", PROFILE + r"\Roaming\discord\Cache\Cache_Data", 221, 110 * MB, cache),
        ("temp", tr("Временные файлы пользователя"), local + r"\Temp", 3920, 812 * MB, lambda i: f"tmp{i:04X}.tmp"),
        ("temp", tr("Временные файлы Windows"), r"C:\Windows\Temp", 730, 212 * MB, lambda i: f"{i:08x}.log"),
        ("system", tr("DirectX · кэш шейдеров"), local + r"\D3DSCache", 388, 146 * MB, lambda i: f"{i:016x}\\shader.idx"),
        ("system", tr("Отчёты об ошибках Windows"), r"C:\ProgramData\Microsoft\Windows\WER\ReportArchive", 164, 68 * MB, lambda i: f"AppCrash_{i:x}\\Report.wer"),
        ("databases", "OBS Studio", PROFILE + r"\Roaming\obs-studio\logs", 31, 212 * MB, lambda i: f"2026-12-{1 + i % 9:02d} 1{i % 10}-00-00.txt"),
        ("databases", "Adobe Acrobat", local + r"\Adobe\Acrobat\DC\Cache", 18, 124 * MB, lambda i: f"AcroCef_{i}.dat"),
        ("databases", "Zoom", PROFILE + r"\Roaming\Zoom\logs", 10, 66 * MB, lambda i: f"zoom_{i}.log"),
    ]:
        findings += files(category, label, root, count, total, names, generator)
    for finding in findings:
        finding.selected = finding.category != "databases"
    skipped = "Пропущено: {0} — приложение работает или список процессов недоступен."
    return ScanResult(findings=findings, notes=[tr(skipped, "Discord"), tr(skipped, "Steam"),
                                                tr("{0}: правила реестра (RegKey) не применяются: {1}.", "winapp2.ini", 412),
                                                tr("Недоступно: {0} ({1})", r"C:\ProgramData\Packages", "Access is denied")])


def sample_leftovers() -> ScanResult:
    findings = [
        Finding("orphans", "OldEditor", PROFILE + r"\Roaming\OldEditor", 184 * MB, kind="tree", selected=False,
                details=tr("Удаление безвозвратно — выбирайте, только если программа удалена и её данные не нужны.")),
        Finding("orphans", "GameLauncher", r"C:\ProgramData\GameLauncher", 96 * MB, kind="tree", selected=False,
                details=tr("Удаление безвозвратно — выбирайте, только если программа удалена и её данные не нужны.")),
        Finding("registry", "PhotoTool 2.1", r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PhotoTool",
                kind="registry", registry={"kind": "uninstall", "view": 64}, selected=False,
                details=tr("{0} бит · папка установки и деинсталлятор отсутствуют. Проверьте вручную.", 64)),
        Finding("registry", "VideoConverter", r"HKEY_LOCAL_MACHINE\SOFTWARE\VideoConverter", kind="registry", selected=False,
                registry={"kind": "software", "view": 64, "key_count": 3, "review_required": True},
                details=tr("Ключ и его подразделы пусты. Это не доказывает, что приложение удалено.")),
        Finding("empty", tr("Пустая папка приложения"), PROFILE + r"\Local\FormerTool", kind="directory", selected=False),
        Finding("empty", tr("Пустая папка приложения"), PROFILE + r"\Roaming\Updater", kind="directory", selected=False),
    ]
    return ScanResult(findings=findings)


def seed_history(storage: Storage):
    now = datetime(2026, 12, 9, 14, 52, tzinfo=timezone.utc)
    for days, freed, removed, skipped, status in ((0, 2.4 * GB, 9204, 12, "complete"), (6, 3.1 * GB, 11840, 4, "complete"),
                                                  (13, 0.9 * GB, 3122, 0, "cancelled"), (21, 6.2 * GB, 20511, 31, "complete")):
        date = now - timedelta(days=days, hours=days % 5)
        path = storage.root / "history" / f"{date:%Y%m%d-%H%M%S}-sample.json"
        storage.write_json(path, {"date": date.isoformat(), "status": status, "freed": int(freed), "removed": removed,
                                  "skipped": skipped, "backups": []})


def wallpaper(width, height, dark, ratio=2.0) -> QPixmap:
    """An abstract desktop to show what the translucent window lets through."""
    pixmap = QPixmap(round(width * ratio), round(height * ratio))
    pixmap.setDevicePixelRatio(ratio)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(QRectF(0, 0, width, height), QColor("#0c1222" if dark else "#dfe7f3"))
    blobs = ([(.18, .30, .45, "#1f63d6"), (.78, .22, .38, "#7a3fe0"), (.62, .86, .42, "#0b9a96"), (.08, .92, .26, "#e2783e"),
              (.95, .70, .30, "#c23b7a")] if dark else
             [(.18, .30, .45, "#7fb2ff"), (.78, .22, .38, "#c6a8ff"), (.62, .86, .42, "#86e0d6"), (.08, .92, .26, "#ffc39a"),
              (.95, .70, .30, "#ffaad0")])
    for x, y, radius, color in blobs:
        gradient = QRadialGradient(QPointF(width * x, height * y), width * radius)
        gradient.setColorAt(0, QColor(color))
        fade = QColor(color)
        fade.setAlpha(0)
        gradient.setColorAt(1, fade)
        painter.fillRect(QRectF(0, 0, width, height), gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    for x, y, size, color in ((.30, .12, 140, "#ffffff"), (.55, .55, 220, "#ffd166"), (.85, .45, 120, "#06d6a0"), (.12, .62, 180, "#ef476f")):
        shade = QColor(color)
        shade.setAlpha(150 if dark else 170)
        painter.setBrush(shade)
        painter.drawEllipse(QPointF(width * x, height * y), size / 2, size / 2)
    painter.end()
    return pixmap


def title_bar(painter: QPainter, rect: QRectF):
    """A Windows 11 title bar over acrylic: icon, title and caption buttons (drawn by Windows in the real app)."""
    p = ui.P()
    painter.drawPixmap(QPointF(rect.left() + 12, rect.top() + 8), ui.app_mark(16, 2.0))
    painter.setFont(font("caption"))
    painter.setPen(rgba(p.text))
    painter.drawText(QRectF(rect.left() + 40, rect.top(), 400, rect.height()), Qt.AlignmentFlag.AlignVCenter, f"GetClean {__version__}")
    x = rect.right() - 46 * 3
    for glyph in ("subtract", "square", "dismiss"):
        painter.drawPixmap(QPointF(x + 18, rect.top() + 11), ui.icon_pixmap(glyph, p.text, 10, False, 2.0))
        x += 46


def on_desktop(window, dark, width, height, margin=(120, 72)) -> QPixmap:
    ratio = 2.0
    full = height + TITLE_BAR
    desk = wallpaper(width + margin[0] * 2, full + margin[1] * 2, dark, ratio)
    area = desk.copy(round(margin[0] * ratio), round((margin[1] + TITLE_BAR) * ratio), round(width * ratio), round(height * ratio))
    area.setDevicePixelRatio(ratio)
    window.backdrop.behind = backdrop.blurred(area)
    window.backdrop.translucent = True
    window.resize(width, height)
    QApplication.processEvents()
    shot = window.grab()
    bar_area = desk.copy(round(margin[0] * ratio), round(margin[1] * ratio), round(width * ratio), round(TITLE_BAR * ratio))
    bar_area.setDevicePixelRatio(ratio)
    result = QPixmap(desk.size())
    result.setDevicePixelRatio(ratio)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawPixmap(0, 0, desk)
    frame = QRectF(margin[0], margin[1], width, full)
    for step in range(18, 0, -1):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 5 if dark else 3))
        painter.drawRoundedRect(frame.adjusted(-step, -step * .6, step, step * 1.4), 8 + step, 8 + step)
    path = QPainterPath()
    path.addRoundedRect(frame, 8, 8)
    painter.setClipPath(path)
    # The title bar shares the window's acrylic: the same blur, luminosity and tint.
    bar = QRectF(frame.left(), frame.top(), width, TITLE_BAR)
    painter.drawPixmap(bar, backdrop.blurred(bar_area), QRectF(0, 0, width, TITLE_BAR))
    painter.fillRect(bar, rgba("#2a2a2a" if dark else "#fafafa", 0.40))
    start, _ = backdrop.tint_colors(ui.P())
    painter.fillRect(bar, start)
    title_bar(painter, bar)
    painter.drawPixmap(QPointF(frame.left(), frame.top() + TITLE_BAR), shot)
    painter.setClipping(False)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QColor(255, 255, 255, 40) if dark else QColor(0, 0, 0, 40))
    painter.drawRoundedRect(frame.adjusted(.5, .5, -.5, -.5), 8, 8)
    painter.end()
    return result


def build(theme: str, data: Path, language: str):
    storage = Storage(data / theme)
    storage.save_settings({**storage.read_settings(), "theme": theme, "accent_color": "system", "translucency": True, "language": language})
    seed_history(storage)
    window = app_module.MainWindow(storage)
    window.show()
    window.disk_path = "C:\\"
    window.data_label.setText(tr("Данные: {0}", r"C:\Users\User\AppData\Local\GetClean"))
    window.scan_done("clean", sample_scan())
    window.scan_done("leftovers", sample_leftovers())
    window.refresh_rules_summary()
    window.refresh_disk()
    window.exclusions.addItems([r"D:\Projects", r"C:\Users\User\Videos\Raw"])
    window.clean_table.table.setExpanded(window.clean_table.groups.index(0, 0), True)
    window.clean_table.table.setExpanded(window.clean_table.groups.index(0, 0, window.clean_table.groups.index(0, 0)), False)
    return window


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots")
    parser.add_argument("--theme", choices=("dark", "light", "both"), default="both")
    parser.add_argument("--language", choices=("en", "ru"), default="en")
    parser.add_argument("--pages", default="home,cleanup,leftovers,settings")
    parser.add_argument("--size", default="1200x780")
    parser.add_argument("--format", choices=("png", "webp", "jpg"), default="webp")
    args = parser.parse_args()
    application = QApplication(sys.argv[:1])
    application.setStyle("Fusion")
    if os.name == "nt":
        for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "SegUIVar.ttf"):
            QFontDatabase.addApplicationFont(str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts" / name))
    application.setFont(font("body"))
    set_language(args.language)
    # Show the app as on Windows 11: acrylic available, running elevated, on drive C:.
    backdrop.supported = lambda: True
    app_module.is_admin = lambda: True
    Usage = namedtuple("Usage", "total used free")
    app_module.shutil.disk_usage = lambda path: Usage(476 * GB, 312 * GB, 164 * GB)
    width, height = (int(v) for v in args.size.split("x"))
    args.out.mkdir(parents=True, exist_ok=True)
    themes = ("dark", "light") if args.theme == "both" else (args.theme,)
    with tempfile.TemporaryDirectory() as data:
        for theme in themes:
            window = build(theme, Path(data), args.language)
            for name in args.pages.split(","):
                window.select_page(PAGES[name])
                path = args.out / f"{name}-{theme}.{args.format}"
                image = on_desktop(window, theme == "dark", width, height).toImage()
                if not image.save(str(path), quality=90 if args.format != "png" else -1):
                    raise RuntimeError(f"Cannot save {path}")
                print(path)
            window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
