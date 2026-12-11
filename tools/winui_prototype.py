"""WinUI prototype of the GetClean interface, with sample data; nothing is scanned or deleted.

    python tools/winui_prototype.py --out artifacts/winui --theme dark
    python tools/winui_prototype.py --show            # interactive window

Pages: 0 Home, 1 Cleanup (with scan results), 5 Settings.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRadialGradient  # noqa: E402
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLineEdit, QScrollArea, QSpinBox,  # noqa: E402
                               QStackedWidget, QVBoxLayout, QWidget)

from getclean.fluent import controls as ui  # noqa: E402
from getclean.fluent.backdrop import Backdrop, blurred, enable_system_backdrop  # noqa: E402
from getclean.fluent.theme import font, palette, stylesheet  # noqa: E402

PAGES = [("Главная", "home"), ("Очистка", "broom"), ("Остатки программ", "box"), ("Анализ диска", "data_pie"),
         ("История", "history")]


def page(title):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(40, 28, 40, 32)
    layout.setSpacing(4)
    heading = ui.label(title, "title")
    heading.setContentsMargins(0, 0, 0, 16)
    layout.addWidget(heading)
    return widget, layout


def scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(widget)
    area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    area.viewport().setAutoFillBackground(False)
    widget.setAutoFillBackground(False)
    return area


def stat_card(glyph, title, value, caption):
    card = ui.Card(8)
    column = QVBoxLayout(card)
    column.setContentsMargins(16, 14, 16, 14)
    column.setSpacing(2)
    top = QHBoxLayout()
    top.setSpacing(8)
    top.addWidget(ui.Icon(glyph, 16, ui.P().accent_text))
    top.addWidget(ui.label(title, "caption", ui.P().text_secondary), 1)
    column.addLayout(top)
    column.addSpacing(4)
    column.addWidget(ui.label(value, "subtitle"))
    column.addWidget(ui.label(caption, "caption", ui.P().text_secondary))
    return card


def legend(color, text):
    row = QHBoxLayout()
    row.setSpacing(6)
    dot = QWidget()
    dot.setFixedSize(8, 8)
    dot.setStyleSheet(f"background: {ui.css_color(color)}; border-radius: 4px;")
    row.addWidget(dot)
    row.addWidget(ui.label(text, "caption", ui.P().text_secondary))
    return row


def home():
    p = ui.P()
    widget, layout = page("Главная")
    hero = ui.Card(8)
    column = QVBoxLayout(hero)
    column.setContentsMargins(24, 20, 24, 20)
    column.setSpacing(10)
    top = QHBoxLayout()
    names = QVBoxLayout()
    names.setSpacing(0)
    names.addWidget(ui.label("Локальный диск (C:)", "subtitle"))
    names.addWidget(ui.label("Занято 312 ГБ из 476 ГБ", "body", p.text_secondary))
    top.addLayout(names, 1)
    free = QVBoxLayout()
    free.setSpacing(0)
    value = ui.label("164 ГБ", "title")
    value.setAlignment(Qt.AlignmentFlag.AlignRight)
    free.addWidget(value)
    caption = ui.label("свободно", "caption", p.text_secondary)
    caption.setAlignment(Qt.AlignmentFlag.AlignRight)
    free.addWidget(caption)
    top.addLayout(free)
    column.addLayout(top)
    colors = (p.accent_fill, ui.color_hex(p.accent_fill) + "", "#8764b8", "#c19c00")
    from PySide6.QtGui import QColor
    second = QColor(p.accent_fill).darker(140).name() if p.dark else QColor(p.accent_fill).lighter(160).name()
    column.addWidget(ui.StorageBar([(.22, p.accent_fill), (.28, second), (.08, "#c19c00" if not p.dark else "#e8b500"),
                                    (.075, "#8764b8" if not p.dark else "#b4a0ff")]))
    legends = QHBoxLayout()
    legends.setSpacing(18)
    for color, text in ((p.accent_fill, "Система · 104 ГБ"), (second, "Приложения · 134 ГБ"),
                        ("#c19c00" if not p.dark else "#e8b500", "Временные файлы · 38 ГБ"),
                        ("#8764b8" if not p.dark else "#b4a0ff", "Другое · 36 ГБ")):
        legends.addLayout(legend(color, text))
    legends.addStretch()
    column.addLayout(legends)
    column.addSpacing(6)
    column.addWidget(ui.hline())
    column.addSpacing(6)
    action = QHBoxLayout()
    action.setSpacing(12)
    action.addWidget(ui.Icon("sparkle", 20, p.accent_text, True))
    words = QVBoxLayout()
    words.setSpacing(0)
    words.addWidget(ui.label("Можно освободить около 3,8 ГБ", "body_strong"))
    words.addWidget(ui.label("По сканированию сегодня в 14:52 · пароли, закладки и сессии не затрагиваются", "caption", p.text_secondary))
    action.addLayout(words, 1)
    action.addWidget(ui.button("Подробнее"))
    scan = ui.button("Сканировать", "accent", "search")
    scan.setMinimumWidth(140)
    action.addWidget(scan)
    column.addLayout(action)
    layout.addWidget(hero)
    layout.addSpacing(8)
    stats = QHBoxLayout()
    stats.setSpacing(8)
    for args in (("arrow_download", "Освобождено всего", "12,6 ГБ", "за 14 очисток"),
                 ("history", "Последняя очистка", "9 декабря", "освобождено 2,4 ГБ"),
                 ("database", "Базы правил", "3 720 правил", "winapp2.ini · версия 261121")):
        stats.addWidget(stat_card(*args), 1)
    layout.addLayout(stats)
    layout.addWidget(ui.section_header("Что очищать"))
    rows = [("globe", "Браузеры", "Кэш страниц, скриптов и шейдеров. Пароли, история и сессии сохраняются.", True),
            ("apps", "Приложения", "Мессенджеры, редакторы, игровые клиенты и инструменты разработки.", True),
            ("document", "Временные файлы", "Temp, временные папки приложений Store и Prefetch.", True),
            ("developer_board", "Система и графика", "Отчёты об ошибках, дампы сбоев, кэши шейдеров и обновлений.", True),
            ("database", "Базы правил", "winapp2.ini и ваши базы: кэши и журналы тысяч программ. Находки выбираются вручную.", True)]
    for glyph, title, description, checked in rows:
        layout.addWidget(ui.SettingsCard(glyph, title, description, ui.ToggleSwitch(checked)))
    layout.addSpacing(16)
    layout.addWidget(ui.InfoBar("Ваши данные в безопасности", "Пароли, закладки, документы и сессии браузеров остаются на месте.",
                                "info", closable=False))
    layout.addStretch()
    return widget


def group(glyph, title, description, size, count, state, rows=(), tag=None):
    p = ui.P()
    header = ui.Card(4, corners=(True, True, not rows, not rows))
    header.setMinimumHeight(64)
    row = QHBoxLayout(header)
    row.setContentsMargins(16, 8, 16, 8)
    row.setSpacing(14)
    row.addWidget(ui.CheckBox(state=state))
    row.addWidget(ui.Icon(glyph, 20, p.text))
    texts = QVBoxLayout()
    texts.setSpacing(0)
    line = QHBoxLayout()
    line.setSpacing(8)
    line.addWidget(ui.label(title, "body_strong"))
    if tag:
        line.addWidget(tag)
    line.addStretch()
    texts.addLayout(line)
    texts.addWidget(ui.label(description, "caption", p.text_secondary))
    row.addLayout(texts, 1)
    numbers = QVBoxLayout()
    numbers.setSpacing(0)
    big = ui.label(size, "body_strong")
    big.setAlignment(Qt.AlignmentFlag.AlignRight)
    numbers.addWidget(big)
    small = ui.label(count, "caption", p.text_secondary)
    small.setAlignment(Qt.AlignmentFlag.AlignRight)
    numbers.addWidget(small)
    row.addLayout(numbers)
    row.addSpacing(4)
    row.addWidget(ui.Icon("chevron_down", 16, p.text, rotation=180 if rows else 0))
    items = []
    for index, (name, path, item_size, checked) in enumerate(rows):
        card = ui.Card(4, True, corners=(False, False, index == len(rows) - 1, index == len(rows) - 1))
        card.setMinimumHeight(52)
        line = QHBoxLayout(card)
        line.setContentsMargins(52, 4, 52, 4)
        line.setSpacing(14)
        line.addWidget(ui.CheckBox(state=Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked))
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(ui.label(name, "body"))
        texts.addWidget(ui.label(path, "caption", p.text_tertiary))
        line.addLayout(texts, 1)
        value = ui.label(item_size, "body", p.text_secondary)
        line.addWidget(value)
        items.append(card)
    return ui.ExpanderGroup(header, items)


def cleanup():
    p = ui.P()
    widget, layout = page("Очистка")
    commands = QHBoxLayout()
    commands.setSpacing(8)
    commands.addWidget(ui.button("Сканировать", "accent", "search"))
    commands.addWidget(ui.button("Сохранить отчёт", "", "arrow_download"))
    commands.addWidget(ui.button("Примечания · 4", "subtle", "document_bullet_list"))
    commands.addStretch()
    search = QLineEdit()
    search.setPlaceholderText("Поиск по названию или пути")
    search.setFont(font("body"))
    search.setFixedWidth(280)
    commands.addWidget(search)
    layout.addLayout(commands)
    layout.addSpacing(12)
    layout.addWidget(ui.InfoBar("Сканирование завершено", "Найдено 12 483 объекта на 3,8 ГБ. Discord и Steam запущены — их кэш пропущен.",
                                "success"))
    layout.addSpacing(6)
    layout.addWidget(ui.SelectorBar(["Все · 3,8 ГБ", "Браузеры", "Приложения", "Временные файлы", "Система", "Базы правил"]))
    layout.addSpacing(8)
    checked, partial, empty = Qt.CheckState.Checked, Qt.CheckState.PartiallyChecked, Qt.CheckState.Unchecked
    layout.addWidget(group("globe", "Браузеры", "Google Chrome, Microsoft Edge, Firefox, Яндекс Браузер", "1,3 ГБ", "4 318 файлов", checked, [
        ("Google Chrome · Default", r"C:\Users\User\AppData\Local\Google\Chrome\User Data\Default\Cache", "842 МБ", True),
        ("Microsoft Edge · Default", r"C:\Users\User\AppData\Local\Microsoft\Edge\User Data\Default\Code Cache", "318 МБ", True),
        ("Firefox · default-release", r"C:\Users\User\AppData\Local\Mozilla\Firefox\Profiles\x1y2z3.default-release\cache2", "124 МБ", True),
        ("Яндекс Браузер · Default", r"C:\Users\User\AppData\Local\Yandex\YandexBrowser\User Data\Default\GPUCache", "56 МБ", True)]))
    layout.addSpacing(4)
    layout.addWidget(group("apps", "Приложения", "Telegram, Visual Studio Code, Spotify и ещё 9", "1,1 ГБ", "2 904 файла", checked))
    layout.addSpacing(4)
    layout.addWidget(group("document", "Временные файлы", "Temp пользователя и Windows, приложения Store", "1,0 ГБ", "4 650 файлов", partial))
    layout.addSpacing(4)
    layout.addWidget(group("developer_board", "Система и графика", "Отчёты об ошибках, кэши шейдеров NVIDIA и DirectX", "214 МБ", "552 файла", checked))
    layout.addSpacing(4)
    layout.addWidget(group("database", "Базы правил", "winapp2.ini: OBS Studio, Adobe Acrobat, Zoom и ещё 58 программ", "402 МБ", "59 файлов", empty,
                           tag=ui.tag("Выбор вручную")))
    layout.addStretch()
    return widget


def cleanup_footer():
    p = ui.P()
    bar = QWidget()
    bar.setFixedHeight(72)
    row = QHBoxLayout(bar)
    row.setContentsMargins(40, 0, 40, 0)
    row.setSpacing(12)
    texts = QVBoxLayout()
    texts.setSpacing(0)
    texts.addStretch()
    texts.addWidget(ui.label("Выбрано 11 290 объектов · 3,2 ГБ", "body_strong"))
    texts.addWidget(ui.label("Файлы удаляются безвозвратно. Свежие и занятые файлы будут пропущены.", "caption", p.text_secondary))
    texts.addStretch()
    row.addLayout(texts, 1)
    row.addWidget(ui.button("Снять выбор"))
    clean = ui.button("Очистить", "accent", "delete")
    clean.setMinimumWidth(130)
    row.addWidget(clean)
    wrapper = QWidget()
    column = QVBoxLayout(wrapper)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addWidget(ui.hline())
    column.addWidget(bar)
    return wrapper


def combo(text, width=200):
    box = QComboBox()
    box.addItem(text)
    box.setFont(font("body"))
    box.setFixedWidth(width)
    return box


def settings():
    p = ui.P()
    widget, layout = page("Параметры")
    layout.addWidget(ui.section_header("Оформление"))
    layout.addWidget(ui.SettingsCard("paint_brush", "Тема приложения", "Светлая, тёмная или как в Windows", combo("Как в системе")))
    layout.addWidget(ui.SettingsCard("color", "Цвет акцента", "Цвет Windows или свой", combo("Системный")))
    layout.addWidget(ui.SettingsCard("window", "Полупрозрачность", "Акриловый фон окна с оттенком цвета акцента", ui.ToggleSwitch(True)))
    layout.addWidget(ui.section_header("Сканирование"))
    age = QSpinBox()
    age.setRange(1, 720)
    age.setValue(24)
    age.setSuffix(" ч")
    age.setFont(font("body"))
    age.setFixedWidth(120)
    age.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
    layout.addWidget(ui.SettingsCard("timer", "Возраст файлов", "Не предлагать файлы, изменённые за последние часы", age))
    layout.addWidget(ui.SettingsCard("folder_prohibited", "Исключения", "2 папки не сканируются и не очищаются", chevron=True))
    layout.addWidget(ui.section_header("Базы правил"))
    importer = ui.button("Импортировать…", "", "arrow_import")
    header = ui.SettingsCard("database", "Базы в формате winapp2.ini",
                             "Находки из баз не отмечаются сами. Импортированные файлы действуют только внутри вашего профиля.",
                             importer, chevron="up", corners=(True, True, False, False))
    rows = []
    entries = [("winapp2.ini", "Встроенная · версия 261121 · 3 720 правил", ui.ToggleSwitch(True), None),
               ("winsys.ini", "Не добавлена · системные правила (имя файла как в CCleaner)", ui.button("Добавить…"), None),
               ("winsys2.ini", "Ваш файл · 42 правила · только папки профиля", ui.ToggleSwitch(True), None),
               ("winapp3.ini", "Не добавлена · агрессивные правила Winapp2, могут повредить систему", ui.button("Добавить…"),
                ui.tag("Опасно", p.critical, p.critical_bg))]
    for index, (name, description, control, badge) in enumerate(entries):
        last = index == len(entries) - 1
        controls = QHBoxLayout()
        controls.setSpacing(8)
        if badge is not None:
            controls.addWidget(badge)
        controls.addWidget(control)
        if name == "winsys2.ini":
            more = ui.button("", "subtle", "more_horizontal")
            more.setFixedSize(32, 32)
            controls.addWidget(more)
        rows.append(ui.SettingsCard("", name, description, controls, corners=(False, False, last, last), secondary=True, indent=True))
    layout.addWidget(ui.ExpanderGroup(header, rows))
    layout.addWidget(ui.section_header("О программе"))
    about = ui.Card(4)
    about.setMinimumHeight(68)
    row = QHBoxLayout(about)
    row.setContentsMargins(16, 10, 16, 10)
    row.setSpacing(16)
    mark = ui.QLabel()
    mark.setPixmap(ui.app_mark(20))
    row.addWidget(mark)
    texts = QVBoxLayout()
    texts.setSpacing(0)
    texts.addWidget(ui.label("GetClean", "body"))
    texts.addWidget(ui.label("Версия 1.3.0 · Free · без телеметрии · © qlarens", "caption", p.text_secondary))
    row.addLayout(texts, 1)
    row.addWidget(ui.button("Free и Pro", "hyperlink"))
    row.addWidget(ui.button("Сообщить об ошибке", "", "open"))
    layout.addWidget(about)
    layout.addStretch()
    return widget


def placeholder(title):
    widget, layout = page(title)
    layout.addWidget(ui.label("Будет перенесено на тех же компонентах.", "body", ui.P().text_secondary))
    layout.addStretch()
    return widget


class Window(QWidget):
    def __init__(self, dark=True, accent="#0078d4", current=0):
        super().__init__()
        p = palette(dark, accent)
        ui.set_palette(p)
        QApplication.instance().setStyleSheet(stylesheet(p))
        self.setWindowTitle("GetClean")
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.backdrop = Backdrop(p, self)
        self.backdrop.lower()
        root.addWidget(ui.TitleBar("GetClean", "Free"))
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.navigation = ui.NavigationView(PAGES, [("Параметры", "settings")], width=280)
        self.navigation.items[2].badge = "6"
        body.addWidget(self.navigation)
        self.layer = ui.Layer()
        column = QVBoxLayout(self.layer)
        column.setContentsMargins(1, 1, 0, 0)
        column.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.addWidget(scroll(home()))
        cleanup_page = QWidget()
        cleanup_layout = QVBoxLayout(cleanup_page)
        cleanup_layout.setContentsMargins(0, 0, 0, 0)
        cleanup_layout.setSpacing(0)
        cleanup_layout.addWidget(scroll(cleanup()), 1)
        cleanup_layout.addWidget(cleanup_footer())
        self.stack.addWidget(cleanup_page)
        for title, _ in PAGES[2:]:
            self.stack.addWidget(scroll(placeholder(title)))
        self.stack.addWidget(scroll(settings()))
        column.addWidget(self.stack)
        body.addWidget(self.layer, 1)
        root.addLayout(body, 1)
        self.navigation.current_changed.connect(self.stack.setCurrentIndex)
        self.navigation.select(current)

    def resizeEvent(self, event):
        self.backdrop.setGeometry(self.rect())
        super().resizeEvent(event)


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
    # A few sharp shapes, so the blur behind the window is visible.
    painter.setPen(Qt.PenStyle.NoPen)
    for x, y, size, color in ((.30, .12, 140, "#ffffff"), (.55, .55, 220, "#ffd166"), (.85, .45, 120, "#06d6a0"), (.12, .62, 180, "#ef476f")):
        shade = QColor(color)
        shade.setAlpha(150 if dark else 170)
        painter.setBrush(shade)
        painter.drawEllipse(QPointF(width * x, height * y), size / 2, size / 2)
    painter.end()
    return pixmap


def on_desktop(window, dark, width, height, margin=(120, 72)) -> QPixmap:
    """Render the window over a wallpaper with simulated acrylic, rounded corners and a shadow."""
    ratio = 2.0
    desktop_size = (width + margin[0] * 2, height + margin[1] * 2)
    desk = wallpaper(*desktop_size, dark, ratio)
    area = desk.copy(round(margin[0] * ratio), round(margin[1] * ratio), round(width * ratio), round(height * ratio))
    area.setDevicePixelRatio(ratio)
    window.backdrop.behind = blurred(area)
    window.resize(width, height)
    window.show()
    QApplication.processEvents()
    shot = window.grab()
    result = QPixmap(desk.size())
    result.setDevicePixelRatio(ratio)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.drawPixmap(0, 0, desk)
    frame = QRectF(margin[0], margin[1], width, height)
    for step in range(18, 0, -1):  # Soft shadow, deeper below the window.
        shadow = QColor(0, 0, 0, round(5 if dark else 3))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow)
        painter.drawRoundedRect(frame.adjusted(-step, -step * .6, step, step * 1.4), 8 + step, 8 + step)
    path = QPainterPath()
    path.addRoundedRect(frame, 8, 8)
    painter.setClipPath(path)
    painter.drawPixmap(frame.topLeft(), shot)
    painter.setClipping(False)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QColor(255, 255, 255, 40) if dark else QColor(0, 0, 0, 40))
    painter.drawRoundedRect(frame.adjusted(.5, .5, -.5, -.5), 8, 8)
    painter.end()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Folder for PNG screenshots")
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--accent", default="#0078d4")
    parser.add_argument("--pages", default="0,1,5")
    parser.add_argument("--size", default="1200x820")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    width, height = (int(v) for v in args.size.split("x"))
    if args.show:
        window = Window(args.theme == "dark", args.accent)
        window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        window.resize(width, height)
        window.show()
        window.backdrop.system = enable_system_backdrop(window, args.theme == "dark")
        return app.exec()
    args.out.mkdir(parents=True, exist_ok=True)
    for index in (int(i) for i in args.pages.split(",")):
        window = Window(args.theme == "dark", args.accent, index)
        path = args.out / f"page{index}-{args.theme}.png"
        on_desktop(window, args.theme == "dark", width, height).save(str(path))
        print(path)
        window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
