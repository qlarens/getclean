from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

from PySide6.QtCore import QLockFile, QRectF, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QFontDatabase, QFontMetricsF, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QStyle, QStyledItemDelegate, QTextEdit,
    QVBoxLayout, QWidget)

from . import __author__, __version__
from .appearance import THEMES, accent_color, make_accent_dialog
from .catalog import CATEGORIES, DEFAULT_CATEGORIES, LEFTOVER_CATEGORIES
from .elevation import ensure_admin
from .engine import Engine
from .fluent import backdrop
from .fluent import controls as ui
from .fluent.theme import font, palette, qpalette, rgba, stylesheet, system_dark
from .licensing import LicenseConfig, LicenseError, LicenseManager
from .models import ScanResult, count_text, number_text, size_text
from .pro_dialog import ProDialog
from .rules import DATABASES
from .safety import has_link_ancestor, is_admin
from .storage import Storage, data_directory, migrate_legacy_data
from .widgets import FILES, GLYPHS, OBJECTS, FindingsTable, has_size

PAGES = [("Главная", "home"), ("Очистка", "broom"), ("Остатки программ", "box"), ("Анализ диска", "data_pie"), ("История", "history")]
SETTINGS_PAGE = len(PAGES)
ISSUES_URL = "https://github.com/qlarens/scleaner/issues"
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
STATUS = {"running": "Прервана", "failed": "Ошибка", "cancelled": "Остановлена", "complete": "Завершена"}
CLEANUPS = ("очистка", "очистки", "очисток")
RULES = ("правило", "правила", "правил")


def date_text(value) -> str:
    try:
        date = datetime.fromisoformat(value).astimezone()
    except (ValueError, TypeError):
        return "Дата неизвестна"
    return f"{date.day} {MONTHS[date.month - 1]} {date.year}, {date:%H:%M}"


def window_palette(settings):
    theme = settings.get("theme", "system")
    dark = system_dark() if theme == "system" else theme == "dark"
    return palette(dark, accent_color(settings.get("accent_color", "system")))


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int, str)

    def __init__(self, task, parent=None):
        super().__init__(parent)
        self.task = task
        self.cancel = threading.Event()
        self.last_progress = 0.0

    def report(self, value, maximum, text):
        now = time.monotonic()
        if now - self.last_progress >= 0.08 or (maximum and value == maximum):
            self.progress.emit(value, maximum, text)
            self.last_progress = now

    def run(self):
        try:
            self.done.emit(self.task(self.cancel, self.report))
        except Exception as error:
            self.failed.emit(f"{type(error).__name__}: {error}")


class Dot(QWidget):
    """A legend marker."""

    def __init__(self, tone):
        super().__init__()
        self.tone = tone
        self.setFixedSize(8, 8)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(rgba(ui.tone_color(self.tone)))
        painter.drawEllipse(QRectF(self.rect()))


class HistoryDelegate(QStyledItemDelegate):
    """History records as cards: status, date, freed space."""

    def sizeHint(self, option, index):
        return QSize(200, 70 if index.data(Qt.ItemDataRole.UserRole) else 120)

    def paint(self, painter, option, index):
        p = ui.P()
        record = index.data(Qt.ItemDataRole.UserRole)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(0, 2, -1, -2)
        if not record:
            painter.setFont(font("body"))
            painter.setPen(rgba(p.text_secondary))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, index.data(Qt.ItemDataRole.DisplayRole))
            painter.restore()
            return
        path = ui.rounded(rect.adjusted(.5, .5, -.5, -.5), 4)
        painter.fillPath(path, rgba(p.card))
        if option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillPath(path, rgba(p.subtle_hover))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)
        status = record.get("status")
        glyph, tone = {"complete": ("checkmark_circle", "success"), "cancelled": ("warning", "caution"),
                       "running": ("warning", "caution"), "failed": ("error_circle", "critical")}.get(status, ("info", "accent_fill"))
        ratio = painter.device().devicePixelRatioF()
        painter.drawPixmap(rect.left() + 16, rect.center().y() - 10, ui.icon_pixmap(glyph, ui.tone_color(tone), 20, True, ratio))
        freed = size_text(record.get("freed", 0))
        right = rect.right() - 16
        width = max(QFontMetricsF(font("body_strong")).horizontalAdvance(freed), QFontMetricsF(font("caption")).horizontalAdvance("освобождено"))
        painter.setFont(font("body_strong"))
        painter.setPen(rgba(p.text))
        painter.drawText(QRectF(right - width, rect.top(), width, rect.height() / 2 + 1), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, freed)
        painter.setFont(font("caption"))
        painter.setPen(rgba(p.text_secondary))
        painter.drawText(QRectF(right - width, rect.center().y() + 1, width, rect.height() / 2), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, "освобождено")
        x = rect.left() + 52
        text_width = right - width - 16 - x
        painter.setFont(font("body"))
        painter.setPen(rgba(p.text))
        painter.drawText(QRectF(x, rect.top(), text_width, rect.height() / 2 + 1), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                         f"{date_text(record.get('date'))} · {STATUS.get(status, 'Неизвестно')}")
        painter.setFont(font("caption"))
        painter.setPen(rgba(p.text_secondary))
        painter.drawText(QRectF(x, rect.center().y() + 1, text_width, rect.height() / 2), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                         f"Удалено {number_text(record.get('removed', 0))} · пропущено {number_text(record.get('skipped', 0))}"
                         + (f" · копий реестра: {len(record.get('backups', []))}" if record.get("backups") else ""))
        painter.restore()


class MainWindow(QMainWindow):
    def __init__(self, storage=None, engine=None, license_config=None):
        super().__init__()
        self.storage = storage or Storage()
        self.settings = self.storage.read_settings()
        self.licenses = LicenseManager(self.storage, license_config)
        self.pro_dialog = None
        self.engine = engine or Engine(storage=self.storage)
        self.worker = None
        self.busy = False
        self.closing = False
        self.results = {"clean": ScanResult(), "leftovers": ScanResult(), "large": ScanResult()}
        self.large_root = None
        self.accent_dialog = None
        self.scan_time = None
        self.palette_value = window_palette(self.settings)
        ui.set_palette(self.palette_value)
        self.acrylic_available = backdrop.supported()
        if self.acrylic_available:
            # Must be set before the native window exists; DWM then draws acrylic behind the window.
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(f"GetClean {__version__}")
        self.setMinimumSize(720, 560)
        self.fit_to_screen()
        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        self.backdrop = backdrop.Backdrop(central)
        self.backdrop.translucent = self.settings["translucency"]
        body = QHBoxLayout(central)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.navigation = ui.NavigationView(PAGES, [("Параметры", "settings")], header=self.make_pane_header())
        body.addWidget(self.navigation)
        self.layer = ui.Layer()
        column = QVBoxLayout(self.layer)
        column.setContentsMargins(1, 1, 0, 0)
        column.setSpacing(0)
        self.stack = QStackedWidget()
        column.addWidget(self.stack, 1)
        column.addWidget(self.make_strip())
        body.addWidget(self.layer, 1)
        for page in (self.scroll_page(self.make_overview()), self.make_cleaner(), self.make_leftovers(),
                     self.make_large(), self.make_history(), self.scroll_page(self.make_settings())):
            self.stack.addWidget(page)
        self.nav = self.navigation.items
        self.settings_button = self.nav[SETTINGS_PAGE]
        self.navigation.current_changed.connect(self.page_changed)
        self.apply_theme()
        self.select_page(0)
        self.refresh_history()
        self.refresh_license()
        self.license_timer = QTimer(self)
        self.license_timer.timeout.connect(self.refresh_license)
        self.license_timer.start(30000)
        QTimer.singleShot(0, self.refresh_rules_summary)
        hints = QApplication.styleHints()
        hints.colorSchemeChanged.connect(self.system_theme_changed)

    def fit_to_screen(self):
        screen = self.screen().availableGeometry() if self.screen() else None
        width, height = 1180, 800
        if screen is not None:
            width, height = min(width, screen.width() - 60), min(height, screen.height() - 60)
        self.resize(max(width, self.minimumWidth()), max(height, self.minimumHeight()))

    # Layout ---------------------------------------------------------------

    def make_pane_header(self):
        header = QWidget()
        header.setFixedHeight(44)
        row = QHBoxLayout(header)
        row.setContentsMargins(14, 6, 8, 6)
        row.setSpacing(10)
        self.mark = QLabel()
        self.mark.setFixedSize(20, 20)
        row.addWidget(self.mark)
        self.brand = ui.label("GetClean", "body_strong")
        row.addWidget(self.brand)
        self.pro_button = ui.button("Free", "pill", callback=self.open_pro_dialog)
        self.pro_button.setFont(font("caption", 12, 600))
        self.pro_button.setToolTip("Free и Pro")
        row.addWidget(self.pro_button)
        row.addStretch()
        return header

    def make_strip(self):
        self.operation_frame = QWidget()
        column = QVBoxLayout(self.operation_frame)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(ui.hline())
        row = QHBoxLayout()
        row.setContentsMargins(36, 10, 24, 10)
        row.setSpacing(16)
        self.operation_label = ui.label("Готово к работе", "body")
        self.operation_label.setMinimumWidth(1)
        row.addWidget(self.operation_label, 1)
        self.operation_bar = ui.ProgressBar()
        self.operation_bar.setFixedWidth(220)
        row.addWidget(self.operation_bar)
        self.cancel_button = ui.button("Стоп", icon="record_stop", callback=self.cancel_operation)
        row.addWidget(self.cancel_button)
        column.addLayout(row)
        self.operation_frame.hide()
        return self.operation_frame

    def scroll_page(self, widget, max_width=1060):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        widget.setMaximumWidth(max_width)
        row.addWidget(widget, 1)
        row.addStretch(0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(holder)
        area.viewport().setAutoFillBackground(False)
        return area

    def page(self, title, bottom=28):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(36, 24, 36, bottom)
        layout.setSpacing(4)
        heading = ui.label(title, "title")
        heading.setContentsMargins(0, 0, 0, 14)
        layout.addWidget(heading)
        return widget, layout

    def command_bar(self, *widgets, search=None):
        row = QHBoxLayout()
        row.setSpacing(8)
        for widget in widgets:
            row.addWidget(widget)
        row.addStretch()
        if search is not None:
            search.setMinimumWidth(160)
            search.setMaximumWidth(280)
            search.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            row.addWidget(search, 1)
        return row

    def export_button(self, kind):
        result = ui.button("", "", "arrow_download", lambda: self.export_result(kind))
        result.setToolTip("Сохранить отчёт")
        result.setAccessibleName("Сохранить отчёт")
        return result

    def footer(self, selection, hint, *buttons):
        wrapper = QWidget()
        column = QVBoxLayout(wrapper)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(ui.hline())
        row = QHBoxLayout()
        row.setContentsMargins(36, 12, 36, 14)
        row.setSpacing(8)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        selection.setMinimumWidth(1)
        texts.addWidget(selection)
        hint_label = ui.label(hint, "caption", "secondary", True)
        hint_label.setMinimumWidth(1)
        texts.addWidget(hint_label)
        row.addLayout(texts, 1)
        for widget in buttons:
            row.addWidget(widget)
        column.addLayout(row)
        return wrapper

    def results_page(self, title):
        """A page with a fixed footer: the list scrolls, the actions stay in view."""
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        page, layout = self.page(title, 12)
        outer.addWidget(page, 1)
        return container, outer, layout

    def flyout_button(self, text, glyph):
        result = ui.button(text, "", glyph)
        flyout = ui.Flyout(self)
        result.clicked.connect(lambda: flyout.show_below(result))
        return result, flyout

    # Pages ----------------------------------------------------------------

    def stat_card(self, glyph, title):
        card = ui.Card(8)
        column = QVBoxLayout(card)
        column.setContentsMargins(16, 14, 16, 14)
        column.setSpacing(2)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(ui.Icon(glyph, 16, "accent"))
        top.addWidget(ui.label(title, "caption", "secondary"), 1)
        column.addLayout(top)
        column.addSpacing(4)
        value = ui.label("—", "subtitle")
        caption = ui.label("", "caption", "secondary")
        column.addWidget(value)
        column.addWidget(caption)
        return card, value, caption

    def legend(self, tone):
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(Dot(tone))
        text = ui.label("", "caption", "secondary")
        row.addWidget(text)
        holder = QWidget()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        return holder, text

    def make_overview(self):
        page, layout = self.page("Главная")
        hero = ui.Card(8)
        column = QVBoxLayout(hero)
        column.setContentsMargins(24, 20, 24, 20)
        column.setSpacing(10)
        top = QHBoxLayout()
        names = QVBoxLayout()
        names.setSpacing(0)
        self.disk_path = Path(os.environ.get("SystemRoot", str(Path.home()))).anchor or str(Path.home())
        self.disk_name = ui.label("", "subtitle")
        self.disk_used = ui.label("", "body", "secondary")
        names.addWidget(self.disk_name)
        names.addWidget(self.disk_used)
        top.addLayout(names, 1)
        free = QVBoxLayout()
        free.setSpacing(0)
        self.disk_free = ui.label("—", "title")
        self.disk_free.setAlignment(Qt.AlignmentFlag.AlignRight)
        free.addWidget(self.disk_free)
        caption = ui.label("свободно", "caption", "secondary")
        caption.setAlignment(Qt.AlignmentFlag.AlignRight)
        free.addWidget(caption)
        top.addLayout(free)
        column.addLayout(top)
        self.disk_bar = ui.StorageBar()
        column.addWidget(self.disk_bar)
        legends = QHBoxLayout()
        legends.setSpacing(18)
        self.legend_used, self.legend_used_text = self.legend("accent_fill")
        self.legend_found, self.legend_found_text = self.legend("caution")
        self.legend_free, self.legend_free_text = self.legend("tertiary")
        for widget in (self.legend_used, self.legend_found, self.legend_free):
            legends.addWidget(widget)
        legends.addStretch()
        column.addLayout(legends)
        column.addSpacing(6)
        column.addWidget(ui.hline())
        column.addSpacing(6)
        action = QHBoxLayout()
        action.setSpacing(12)
        action.addWidget(ui.Icon("sparkle", 20, "accent", True))
        words = QVBoxLayout()
        words.setSpacing(0)
        self.found_title = ui.label("Сканирование ещё не запускалось", "body_strong", wrap=True)
        self.found_caption = ui.label("Отметьте, что очищать, и нажмите «Сканировать». Пароли, закладки и сессии не затрагиваются.",
                                      "caption", "secondary", True)
        for widget in (self.found_title, self.found_caption):
            widget.setMinimumWidth(1)
            words.addWidget(widget)
        action.addLayout(words, 1)
        self.details_button = ui.button("Подробнее", callback=lambda: self.select_page(1))
        self.details_button.hide()
        action.addWidget(self.details_button)
        self.hero_scan = ui.button("Сканировать", "accent", "search", self.start_scan)
        self.hero_scan.setMinimumWidth(140)
        action.addWidget(self.hero_scan)
        column.addLayout(action)
        layout.addWidget(hero)
        layout.addSpacing(8)
        stats = QHBoxLayout()
        stats.setSpacing(8)
        card, self.freed_value, self.freed_caption = self.stat_card("arrow_download", "Освобождено всего")
        stats.addWidget(card, 1)
        card, self.last_value, self.last_caption = self.stat_card("history", "Последняя очистка")
        stats.addWidget(card, 1)
        card, self.rules_value, self.rules_caption = self.stat_card("database", "Базы правил")
        stats.addWidget(card, 1)
        layout.addLayout(stats)
        layout.addWidget(ui.section_header("Что очищать"))
        self.overview_checks = {}
        for key in DEFAULT_CATEGORIES:
            title, description, _ = CATEGORIES[key]
            switch = ui.ToggleSwitch(key in self.settings["categories"])
            switch.setAccessibleName(title)
            self.overview_checks[key] = switch
            switch.toggled.connect(lambda checked, k=key: self.sync_category(k, checked, "overview"))
            card = ui.SettingsCard(GLYPHS[key], title, description, switch)
            layout.addWidget(card)
            layout.addSpacing(0)
        layout.addSpacing(16)
        layout.addWidget(ui.InfoBar("Ваши данные в безопасности", "Пароли, закладки, документы и сессии браузеров остаются на месте.",
                                    "info", closable=False))
        layout.addStretch()
        self.refresh_disk()
        return page

    def make_cleaner(self):
        container, outer, layout = self.results_page("Очистка")
        self.scan_button = ui.button("Сканировать", "accent", "search", self.start_scan)
        self.categories_button, flyout = self.flyout_button("Категории", "filter")
        flyout.body.addWidget(ui.label("Что сканировать", "body_strong"))
        flyout.body.addSpacing(4)
        self.clean_checks = {}
        for key in DEFAULT_CATEGORIES:
            title, description, _ = CATEGORIES[key]
            check = ui.CheckBox(title, key in self.settings["categories"])
            check.setToolTip(description)
            self.clean_checks[key] = check
            check.toggled.connect(lambda checked, k=key: self.sync_category(k, checked, "clean"))
            flyout.body.addWidget(check)
        self.clean_notes = ui.button("Примечания", "subtle", "document_bullet_list", lambda: self.show_notes("clean"))
        self.clean_table = FindingsTable(categories=DEFAULT_CATEGORIES, levels=("category", "target"), unit=FILES)
        layout.addLayout(self.command_bar(self.scan_button, self.categories_button, self.export_button("clean"), self.clean_notes,
                                          search=self.clean_table.search))
        layout.addSpacing(12)
        self.scan_summary = ui.InfoBar("Сканирование завершено", "", "success")
        self.scan_summary.hide()
        layout.addWidget(self.scan_summary)
        layout.addSpacing(4)
        self.clean_table.model.selection_changed.connect(lambda: self.update_selection("clean"))
        layout.addWidget(self.clean_table, 1)
        self.clean_selection = ui.label("Ничего не выбрано", "body_strong")
        self.clean_select_all = ui.button("Выбрать всё", callback=lambda: self.clean_table.select_visible(True))
        self.clean_clear = ui.button("Снять выбор", callback=lambda: self.clean_table.select_visible(False))
        self.clean_button = ui.button("Очистить", "accent", "delete", lambda: self.start_clean("clean"))
        self.clean_button.setMinimumWidth(130)
        self.clean_button.setEnabled(False)
        outer.addWidget(self.footer(self.clean_selection, "Закройте браузеры и приложения перед сканированием. Свежие и занятые файлы пропускаются.",
                                    self.clean_select_all, self.clean_clear, self.clean_button))
        self.update_category_button()
        return container

    def make_leftovers(self):
        container, outer, layout = self.results_page("Остатки программ")
        layout.addWidget(ui.InfoBar("Нужна проверка", "Отсутствие программы нельзя доказать полностью: находки сняты с выбора, "
                                    "каждую нужно подтвердить.", "warning", closable=False))
        layout.addSpacing(12)
        self.left_scan = ui.button("Проверить", "accent", "search", self.start_leftover_scan)
        self.left_options, flyout = self.flyout_button("Что искать", "filter")
        flyout.body.addWidget(ui.label("Что искать", "body_strong"))
        flyout.body.addSpacing(4)
        self.left_checks = {}
        for key in LEFTOVER_CATEGORIES:
            title, description, _ = CATEGORIES[key]
            self.left_checks[key] = ui.CheckBox(title, True)
            self.left_checks[key].setToolTip(description)
            flyout.body.addWidget(self.left_checks[key])
        flyout.body.addSpacing(6)
        flyout.body.addWidget(ui.hline())
        flyout.body.addSpacing(6)
        self.registry_review = ui.CheckBox("Ручная проверка реестра", True)
        self.registry_review.setToolTip("Также показать ключи без достаточных данных. Выбор каждой записи — вручную; "
                                        "перед удалением нужно подтвердить, что приложение удалено.")
        flyout.body.addWidget(self.registry_review)
        note = ui.label("Также показать ключи без достаточных данных.\nКаждую запись нужно выбрать вручную.", "caption", "secondary")
        note.setContentsMargins(28, 0, 0, 0)
        flyout.body.addWidget(note)
        self.left_notes = ui.button("Причины", "subtle", "document_bullet_list", lambda: self.show_notes("leftovers"))
        self.left_table = FindingsTable(categories=LEFTOVER_CATEGORIES, levels=("category",), unit=OBJECTS,
                                        empty_text="Нажмите «Проверить», чтобы найти папки, ключи реестра и пустые каталоги удалённых программ.")
        layout.addLayout(self.command_bar(self.left_scan, self.left_options, self.export_button("leftovers"), self.left_notes,
                                          search=self.left_table.search))
        layout.addSpacing(12)
        self.left_summary = ui.InfoBar("Проверка завершена", "", "success")
        self.left_summary.hide()
        layout.addWidget(self.left_summary)
        layout.addSpacing(4)
        self.left_table.model.selection_changed.connect(lambda: self.update_selection("leftovers"))
        layout.addWidget(self.left_table, 1)
        self.left_selection = ui.label("Ничего не выбрано", "body_strong")
        self.left_clear = ui.button("Снять выбор", callback=lambda: self.left_table.select_visible(False))
        self.left_clean = ui.button("Удалить", "", "delete", lambda: self.start_clean("leftovers"))
        self.left_clean.setMinimumWidth(120)
        self.left_clean.setEnabled(False)
        outer.addWidget(self.footer(self.left_selection, "Перед удалением ключей реестра создаётся копия. Папки удаляются безвозвратно.",
                                    self.left_clear, self.left_clean))
        return container

    def make_large(self):
        container, outer, layout = self.results_page("Анализ диска")
        self.choose_large_button = ui.button("Выбрать папку…", "", "folder_open", self.choose_large)
        self.large_size = QSpinBox()
        self.large_size.setFont(font("body"))
        self.large_size.setRange(10, 100000)
        self.large_size.setPrefix("от ")
        self.large_size.setSuffix(" МБ")
        self.large_size.setValue(self.settings["large_mb"])
        self.large_size.setFixedWidth(130)
        self.large_size.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.large_size.setAccessibleName("Минимальный размер файла")
        self.large_scan = ui.button("Найти", "accent", "search", self.start_large_scan)
        self.large_scan.setEnabled(False)
        self.large_notes = ui.button("Примечания", "subtle", "document_bullet_list", lambda: self.show_notes("large"))
        self.large_table = FindingsTable(readonly=True, empty_text="Выберите папку и нажмите «Найти»: здесь появятся самые объёмные файлы.")
        layout.addLayout(self.command_bar(self.choose_large_button, self.large_size, self.large_scan, self.export_button("large"),
                                          self.large_notes, search=self.large_table.search))
        layout.addSpacing(10)
        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_row.addWidget(ui.Icon("folder", 16, "secondary"))
        self.large_folder = ui.label("Папка не выбрана", "body", "secondary")
        self.large_folder.setMinimumWidth(1)
        folder_row.addWidget(self.large_folder, 1)
        layout.addLayout(folder_row)
        layout.addSpacing(8)
        self.large_summary = ui.InfoBar("Анализ завершён", "", "success")
        self.large_summary.hide()
        layout.addWidget(self.large_summary)
        layout.addSpacing(4)
        layout.addWidget(self.large_table, 1)
        layout.addSpacing(8)
        layout.addWidget(ui.label("Этот экран ничего не удаляет. Правый клик по файлу → «Показать в Проводнике».", "caption", "secondary", True))
        return container

    def make_history(self):
        container, outer, layout = self.results_page("История")
        self.restore_button = ui.button("Восстановить реестр", "", "arrow_undo", self.restore_registry)
        layout.addLayout(self.command_bar(ui.button("Обновить", "", "arrow_clockwise", self.refresh_history),
                                          ui.button("Папка отчётов", "", "folder_open", self.open_history_folder), self.restore_button))
        layout.addSpacing(12)
        self.history_list = QListWidget()
        self.history_list.setItemDelegate(HistoryDelegate(self.history_list))
        self.history_list.setMouseTracking(True)
        self.history_list.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.history_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.history_list.setStyleSheet("QListWidget::item { padding: 0; margin: 0; }")
        self.history_list.itemDoubleClicked.connect(self.history_details)
        layout.addWidget(self.history_list, 1)
        layout.addSpacing(8)
        layout.addWidget(ui.label("Двойной клик — подробности и причины пропуска. Удалённые файлы не восстанавливаются.", "caption", "secondary", True))
        return container

    def make_settings(self):
        page, layout = self.page("Параметры")
        layout.addWidget(ui.section_header("Оформление"))
        self.theme_combo = QComboBox()
        self.theme_combo.setFont(font("body"))
        self.theme_combo.setItemDelegate(QStyledItemDelegate(self.theme_combo))
        for key, title in THEMES.items():
            self.theme_combo.addItem(title, key)
        self.theme_combo.setCurrentIndex(list(THEMES).index(self.settings["theme"]))
        self.theme_combo.setFixedWidth(200)
        self.theme_combo.setAccessibleName("Тема приложения")
        self.theme_combo.currentIndexChanged.connect(self.change_theme)
        layout.addWidget(ui.SettingsCard("paint_brush", "Тема приложения", "Светлая, тёмная или как в Windows", self.theme_combo))
        self.accent_button = ui.button("Изменить…", callback=self.open_accent_dialog)
        self.accent_card = ui.SettingsCard("color", "Цвет акцента", " ", self.accent_button)
        layout.addWidget(self.accent_card)
        self.translucency_switch = ui.ToggleSwitch(self.settings["translucency"])
        self.translucency_switch.setAccessibleName("Полупрозрачность")
        self.translucency_switch.toggled.connect(self.change_translucency)
        description = "Акриловый фон окна с оттенком цвета акцента"
        if not self.acrylic_available:
            description += ". Нужна Windows 11 22H2 или новее; сейчас фон непрозрачный"
        layout.addWidget(ui.SettingsCard("window", "Полупрозрачность", description, self.translucency_switch))

        layout.addWidget(ui.section_header("Сканирование"))
        self.age = QSpinBox()
        self.age.setFont(font("body"))
        self.age.setRange(1, 720)
        self.age.setSuffix(" ч")
        self.age.setValue(self.settings["age_hours"])
        self.age.setFixedWidth(120)
        self.age.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.age.setAccessibleName("Возраст файлов в часах")
        layout.addWidget(ui.SettingsCard("timer", "Возраст файлов", "Не предлагать файлы, изменённые за последние часы. Минимум — 1 час.", self.age))
        self.exclusions_expander = ui.Expander("folder_prohibited", "Исключения", "Эти папки и всё внутри них не сканируются и не очищаются")
        exclusions = QWidget()
        column = QVBoxLayout(exclusions)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        self.exclusions = QListWidget()
        self.exclusions.setFont(font("body"))
        self.exclusions.addItems(self.settings["exclusions"])
        self.exclusions.setMinimumHeight(80)
        self.exclusions.setMaximumHeight(160)
        self.exclusions.model().rowsInserted.connect(self.update_exclusions_text)
        self.exclusions.model().rowsRemoved.connect(self.update_exclusions_text)
        column.addWidget(self.exclusions)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(ui.button("Добавить папку", "", "add", self.add_exclusion))
        buttons.addWidget(ui.button("Удалить из списка", "", "delete", self.remove_exclusion))
        buttons.addStretch()
        column.addLayout(buttons)
        self.exclusions_expander.add_row(exclusions)
        layout.addWidget(self.exclusions_expander)
        self.update_exclusions_text()

        layout.addWidget(ui.section_header("Базы правил"))
        self.databases_expander = ui.Expander("database", "Базы в формате winapp2.ini", "Находки из баз не отмечаются сами. "
                                              "Импортированные файлы действуют только внутри вашего профиля.", expanded=True)
        self.database_checks, self.database_status, self.database_reset, self.database_import = {}, {}, {}, {}
        for key, info in DATABASES.items():
            controls = QHBoxLayout()
            controls.setSpacing(8)
            if info.dangerous:
                controls.addWidget(ui.Tag("Опасно", "critical"))
            importer = ui.button("Добавить…", "", "arrow_import", lambda checked=False, k=key: self.import_database(k))
            self.database_import[key] = importer
            controls.addWidget(importer)
            reset = ui.button("", "subtle", "arrow_reset", lambda checked=False, k=key: self.remove_database(k))
            reset.setToolTip("Удалить ваш файл " + info.filename)
            reset.setAccessibleName("Удалить ваш файл " + info.filename)
            self.database_reset[key] = reset
            controls.addWidget(reset)
            switch = ui.ToggleSwitch(key in self.settings["databases"])
            switch.setToolTip(info.description)
            switch.setAccessibleName(info.filename)
            self.database_checks[key] = switch
            controls.addWidget(switch)
            row = ui.SettingsCard("", info.filename, info.description, controls, secondary=True, indent=True)
            self.database_status[key] = row.description
            self.databases_expander.add_row(row)
        layout.addWidget(self.databases_expander)
        layout.addSpacing(12)
        save = QHBoxLayout()
        save.setSpacing(12)
        save.addWidget(ui.button("Сохранить настройки", "accent", "save", self.save_settings))
        self.settings_notice = ui.label("Возраст файлов, исключения, базы и выбранные категории применяются после сохранения.", "caption", "secondary", True)
        self.settings_notice.setMinimumWidth(1)
        save.addWidget(self.settings_notice, 1)
        layout.addLayout(save)

        layout.addWidget(ui.section_header("Лицензия"))
        self.license_status = ui.Tag("Free", "accent")
        layout.addWidget(ui.SettingsCard("key", "GetClean Free и Pro", "Ручная очистка бесплатна. Pro готовится к выпуску.",
                                         self.row_of(self.license_status, ui.button("Подробнее…", callback=self.open_pro_dialog))))

        layout.addWidget(ui.section_header("Инструменты Windows"))
        for glyph, title, description, url in (
                ("storage", "Память устройства", "Корзина, контроль памяти и компоненты Windows", "ms-settings:storagesense"),
                ("apps", "Установленные приложения", "Удаление программ штатными средствами Windows", "ms-settings:appsfeatures")):
            card = ui.SettingsCard(glyph, title, description, ui.Icon("open", 16))
            card.set_clickable()
            card.clicked.connect(lambda u=url: QDesktopServices.openUrl(QUrl(u)))
            layout.addWidget(card)

        layout.addWidget(ui.section_header("О программе"))
        about = ui.Card(4)
        row = QHBoxLayout(about)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(16)
        self.about_mark = QLabel()
        self.about_mark.setFixedSize(20, 20)
        row.addWidget(self.about_mark, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(ui.label("GetClean", "body"))
        access = "администратор" if is_admin() else "обычный доступ"
        texts.addWidget(ui.label(f"Версия {__version__} · by {__author__} · {access} · без телеметрии", "caption", "secondary", True))
        data = str(self.storage.root).replace("\\", "\\\u200b")  # Lets a narrow window wrap the path.
        self.data_label = ui.label(f"Данные: {data}", "caption", "tertiary", True)
        self.data_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.data_label.setMinimumWidth(1)
        texts.addWidget(self.data_label)
        row.addLayout(texts, 1)
        row.addWidget(ui.button("Сообщить об ошибке", "", "open", lambda: QDesktopServices.openUrl(QUrl(ISSUES_URL))))
        layout.addWidget(about)
        layout.addStretch()
        return page

    def row_of(self, *widgets):
        row = QHBoxLayout()
        row.setSpacing(12)
        for widget in widgets:
            row.addWidget(widget)
        return row

    # Appearance -------------------------------------------------------------

    def apply_theme(self, accent_setting=None):
        p = self.palette_value
        ui.set_palette(p)
        self.setStyleSheet(stylesheet(p))
        application = QApplication.instance()
        if application is not None:
            application.setPalette(qpalette(p))
        ui.refresh_icons(self)
        for mark in (self.mark, self.about_mark):
            mark.setPixmap(ui.app_mark(20))
        self.setWindowIcon(QIcon(ui.app_mark(64)))
        accent = accent_setting or self.settings["accent_color"]
        self.accent_card.set_description(f"Цвет Windows · {p.accent.upper()}" if accent == "system" else f"Свой цвет · {p.accent.upper()}")
        for widget in self.findChildren(QWidget):
            widget.update()
        self.update_window_frame()

    def apply_accent(self, color):
        """Preview an accent; the setting changes only when the accent dialog is saved."""
        self.palette_value = palette(self.palette_value.dark, accent_color(color))
        self.apply_theme(color)

    def update_window_frame(self):
        if self.isVisible() and os.name == "nt":
            self.backdrop.system = backdrop.set_window_theme(self, self.palette_value.dark,
                                                             self.acrylic_available and self.settings["translucency"])
            self.backdrop.update()

    def save_appearance(self, **values):
        try:
            stored = self.storage.read_settings()
            self.storage.save_settings({**stored, **values})
            self.settings.update(values)
            return True
        except OSError as error:
            self.message("Не удалось сохранить оформление", str(error), True)
            return False

    def change_theme(self, index):
        theme = self.theme_combo.itemData(index)
        if self.save_appearance(theme=theme):
            self.palette_value = window_palette(self.settings)
            self.apply_theme()

    def system_theme_changed(self, *_):
        if self.settings["theme"] == "system":
            self.palette_value = window_palette(self.settings)
            self.apply_theme()

    def change_translucency(self, enabled):
        if self.save_appearance(translucency=enabled):
            self.backdrop.translucent = enabled
            self.update_window_frame()
            self.backdrop.update()

    def open_accent_dialog(self):
        if self.accent_dialog is not None:
            self.accent_dialog.raise_()
            return
        dialog = make_accent_dialog(self.settings["accent_color"], self)
        self.accent_dialog = dialog
        dialog.color_changed.connect(self.apply_accent)

        def finished(result):
            if result == ui.ContentDialog.DialogCode.Accepted:
                try:
                    # Saving appearance must not persist pending category edits.
                    stored = self.storage.read_settings()
                    self.storage.save_settings({**stored, "accent_color": dialog.color})
                    self.settings["accent_color"] = dialog.color
                except OSError as error:
                    self.message("Не удалось сохранить цвет", str(error), True)
            self.palette_value = window_palette(self.settings)
            self.apply_theme()
            self.accent_dialog = None
            dialog.deleteLater()

        dialog.finished.connect(finished)
        dialog.open()

    def showEvent(self, event):
        super().showEvent(event)
        self.update_window_frame()

    def resizeEvent(self, event):
        self.backdrop.setGeometry(self.centralWidget().rect())
        compact = self.width() < 1000
        self.navigation.set_compact(compact)
        self.brand.setVisible(not compact)
        self.pro_button.setVisible(not compact)
        super().resizeEvent(event)

    # Behaviour ------------------------------------------------------------

    def sync_category(self, key, checked, source):
        checks = self.clean_checks if source == "overview" else self.overview_checks
        checks[key].blockSignals(True)
        checks[key].setChecked(checked)
        checks[key].blockSignals(False)
        checks[key].update()
        self.settings["categories"] = [k for k, c in checks.items() if c.isChecked()]
        self.update_category_button()

    def update_category_button(self):
        if hasattr(self, "categories_button"):
            count = sum(c.isChecked() for c in self.clean_checks.values())
            self.categories_button.setText(f"Категории · {count}")

    def refresh_license(self):
        state = self.licenses.state()
        self.license_status.setText(state.title)
        self.license_status.set_tone("success" if state.is_pro else "accent")
        self.pro_button.setText(state.title)

    def open_pro_dialog(self):
        if self.pro_dialog is None:
            self.pro_dialog = ProDialog(self.licenses, self)
            self.pro_dialog.license_changed.connect(self.refresh_license)
        self.pro_dialog.refresh()
        self.pro_dialog.show()
        self.pro_dialog.raise_()
        self.pro_dialog.activateWindow()

    def select_page(self, index):
        self.navigation.select(index)

    def page_changed(self, index):
        self.stack.setCurrentIndex(index)
        if index == 0:
            self.refresh_disk()
        if index == 4:
            self.refresh_history()
        if index == SETTINGS_PAGE:
            self.refresh_databases()

    def refresh_disk(self):
        try:
            usage = shutil.disk_usage(self.disk_path)
        except OSError:
            usage = None
        drive = self.disk_path.rstrip("\\/")
        self.disk_name.setText(f"Локальный диск ({drive})" if len(drive) == 2 and drive[1] == ":" else f"Диск {self.disk_path}")
        found = self.results["clean"].total_size
        if usage is None or not usage.total:
            self.disk_used.setText("Нет данных о диске")
            self.disk_free.setText("—")
            self.disk_bar.set_segments([])
            return
        self.disk_used.setText(f"Занято {size_text(usage.used)} из {size_text(usage.total)}")
        self.disk_free.setText(size_text(usage.free))
        found = min(found, usage.used)
        self.disk_bar.set_segments([((usage.used - found) / usage.total, "accent_fill"), (found / usage.total, "caution")])
        self.legend_used_text.setText(f"Занято · {size_text(usage.used - found)}")
        self.legend_found_text.setText(f"Можно освободить · {size_text(found)}")
        self.legend_found.setVisible(found > 0)
        self.legend_free_text.setText(f"Свободно · {size_text(usage.free)}")

    def refresh_rules_summary(self):
        try:
            databases = [d for d in self.engine.rules.load([k for k in DATABASES if k in self.settings["databases"]]) if not d.error]
        except (OSError, ValueError):
            databases = []
        total = sum(len(d.entries) for d in databases)
        self.rules_value.setText(count_text(total, RULES) if databases else "Отключены")
        names = [d.info.filename + (f" · версия {d.version}" if d.version else "") for d in databases]
        self.rules_caption.setText(", ".join(names[:2]) + (f" и ещё {len(names) - 2}" if len(names) > 2 else "") if names else "Включите их в параметрах")

    def launch(self, task, on_done, title):
        if self.busy:
            return
        self.busy = True
        self.operation_frame.show()
        self.operation_label.setText(title)
        self.operation_bar.setRange(0, 0)
        self.cancel_button.setEnabled(True)
        self.update_buttons()
        self.worker = Worker(task, self)
        self.worker.done.connect(on_done)
        self.worker.failed.connect(self.operation_failed)
        self.worker.progress.connect(self.progress_changed)
        self.worker.finished.connect(self.operation_finished)
        self.worker.start()

    def update_buttons(self):
        for b in (self.hero_scan, self.scan_button, self.left_scan, self.choose_large_button, self.restore_button):
            b.setEnabled(not self.busy)
        self.large_scan.setEnabled(not self.busy and bool(self.large_root))
        for kind, table, clean, extra in (("clean", self.clean_table, self.clean_button, (self.clean_select_all, self.clean_clear)),
                                          ("leftovers", self.left_table, self.left_clean, (self.left_clear,))):
            table.setEnabled(not self.busy)
            clean.setEnabled(not self.busy and any(f.selected for f in self.results[kind].findings))
            for widget in extra:
                widget.setEnabled(not self.busy and bool(self.results[kind].findings))

    def progress_changed(self, value, maximum, text):
        self.operation_label.setText(text[:120])
        self.operation_bar.setRange(0, maximum)
        if maximum:
            self.operation_bar.setValue(value)

    def cancel_operation(self):
        if self.worker:
            self.worker.cancel.set()
            self.cancel_button.setEnabled(False)
            self.operation_label.setText("Останавливаем после текущего объекта…")

    def operation_failed(self, message):
        self.operation_label.setText("Операция не завершена")
        self.message("Не удалось завершить операцию", message, error=True)

    def operation_finished(self):
        self.busy = False
        self.operation_frame.hide()
        self.update_buttons()
        self.refresh_history()
        self.refresh_disk()
        if self.worker:
            self.worker.deleteLater()
            self.worker = None
        if self.closing:
            self.close()

    def start_scan(self):
        if self.busy:
            return
        categories = [key for key, checkbox in self.clean_checks.items() if checkbox.isChecked()]
        if not categories:
            self.message("Выберите категории", "Отметьте хотя бы одну категорию для сканирования.")
            return
        self.select_page(1)
        settings = dict(self.settings)
        self.launch(lambda cancel, progress: self.engine.scan(categories, settings, cancel, progress), lambda result: self.scan_done("clean", result), "Сканирование системы")

    def start_leftover_scan(self):
        categories = [key for key, checkbox in self.left_checks.items() if checkbox.isChecked()]
        if not categories:
            self.message("Выберите категории", "Отметьте папки программ, реестр или пустые папки.")
            return
        settings = {**self.settings, "registry_review": self.registry_review.isChecked()}
        self.launch(lambda cancel, progress: self.engine.scan(categories, settings, cancel, progress), lambda result: self.scan_done("leftovers", result), "Проверка остатков")

    def choose_large(self):
        folder = QFileDialog.getExistingDirectory(self, "Выберите папку для анализа", str(Path.home()))
        if folder:
            self.large_root = folder
            self.large_folder.setText(folder)
            self.large_folder.setToolTip(folder)
            self.large_scan.setEnabled(not self.busy)

    def start_large_scan(self):
        if not self.large_root:
            return
        settings = {**self.settings, "large_mb": self.large_size.value()}
        root = self.large_root
        self.launch(lambda cancel, progress: self.engine.large_files(root, settings, cancel, progress), lambda result: self.scan_done("large", result), "Анализ файлов")

    def scan_done(self, kind, result):
        self.results[kind] = result
        table = {"clean": self.clean_table, "leftovers": self.left_table, "large": self.large_table}[kind]
        table.set_items(result.findings)
        count = len(result.findings)
        summary = f"Найдено {count_text(count, OBJECTS)}"
        if kind != "leftovers" or result.total_size:
            summary += f" на {size_text(result.total_size)}"
        summary += "."
        review_count = sum(f.needs_review for f in result.findings)
        if review_count:
            summary += f" Требуют проверки: {number_text(review_count)}."
        if result.notes:
            summary += f" Примечаний: {len(result.notes)}."
        bar = {"clean": self.scan_summary, "leftovers": self.left_summary, "large": self.large_summary}[kind]
        stopped, finished = {"clean": ("Сканирование остановлено", "Сканирование завершено"),
                             "leftovers": ("Проверка остановлена", "Проверка завершена"),
                             "large": ("Анализ остановлен", "Анализ завершён")}[kind]
        bar.set(stopped if result.cancelled else finished, summary, "warning" if result.cancelled else "success")
        bar.show()
        notes = {"clean": self.clean_notes, "leftovers": self.left_notes, "large": self.large_notes}[kind]
        notes.setText(f"{'Причины' if kind == 'leftovers' else 'Примечания'}" + (f" · {len(result.notes)}" if result.notes else ""))
        if kind == "clean":
            self.scan_time = datetime.now()
            self.found_title.setText(f"Можно освободить около {size_text(result.total_size)}" if count else "Нечего очищать")
            self.found_caption.setText(f"Найдено {count_text(count, OBJECTS)} · сканирование в {self.scan_time:%H:%M} · "
                                       "пароли, закладки и сессии не затрагиваются")
            self.details_button.setVisible(bool(count))
            self.refresh_disk()
        if kind == "leftovers":
            self.nav[2].set_badge(number_text(count) if count else "")
        if kind != "large":
            self.update_selection(kind)
        self.update_buttons()

    def update_selection(self, kind):
        table = self.clean_table if kind == "clean" else self.left_table
        selected = [f for f in table.model.items if f.selected]
        target = self.clean_selection if kind == "clean" else self.left_selection
        text = f"Выбрано {count_text(len(selected), OBJECTS)}" if selected else "Ничего не выбрано"
        if any(has_size(f) for f in selected):  # registry keys and empty folders have no size to show
            text += " · " + size_text(sum(f.size for f in selected))
        target.setText(text)
        if hasattr(self, "restore_button"):
            self.update_buttons()

    def start_clean(self, kind):
        if self.busy:
            return
        selected = [f for f in self.results[kind].findings if f.selected]
        if not selected:
            return
        files = [f for f in selected if f.kind == "file"]
        folders = [f for f in selected if f.kind == "tree"]
        empty = sum(f.kind == "directory" for f in selected)
        registry = [f for f in selected if f.kind == "registry"]
        description = f"Выбрано объектов: {number_text(len(selected))}"
        if files:
            description += f"\nОбъём файлов: {size_text(sum(f.size for f in files))}\n\nКэши и временные файлы будут удалены безвозвратно. Закройте использующие их приложения."
        if folders:
            description += f"\n\nПапок удалённых программ: {len(folders)}, {size_text(sum(f.size for f in folders))}. Они будут удалены безвозвратно со всем содержимым. Перед удалением GetClean ещё раз сверит их со списком установленных программ."
        if empty:
            description += f"\n\nПустых папок: {empty}. Убедитесь, что они вам не нужны."
        if registry:
            description += f"\n\nЗаписей реестра: {len(registry)}. До удаления будет сохранена копия каждой записи. Восстановление — в разделе «История»."
        software = [f for f in registry if f.registry.get("kind") == "software"]
        if software:
            description += f"\n\nВетки HKLM\\SOFTWARE: {len(software)}. Будут удалены и их вложенные настройки — всего ключей: {sum(f.registry.get('key_count', 1) for f in software)}."
        review = [f for f in selected if f.needs_review]
        if review:
            description += "\n\nДля отмеченных ниже объектов GetClean не может доказать, что программа удалена. Подтвердите это сами; не удаляйте данные программ, которыми пользуетесь."
        if not self.confirm("Очистить выбранные объекты?", description, "Начать очистку", review):
            return
        settings = dict(self.settings)
        confirmed = frozenset(f.id for f in review)
        self.launch(lambda cancel, progress: self.engine.clean(selected, settings, cancel, progress, confirmed_registry_ids=confirmed), lambda result: self.clean_done(kind, result), "Очистка выбранного")

    def clean_done(self, kind, result):
        self.results[kind] = ScanResult()
        table = self.clean_table if kind == "clean" else self.left_table
        table.set_items([])
        table.empty.setText("Операция завершена. Повторите сканирование для актуального списка.")
        summary = self.scan_summary if kind == "clean" else self.left_summary
        summary.set("Очистка остановлена" if result.cancelled else "Очистка завершена",
                    f"Удалено: {number_text(result.removed)} · пропущено: {number_text(result.skipped)} · освобождено: {size_text(result.freed)}",
                    "warning" if result.cancelled or result.skipped else "success")
        summary.show()
        if kind == "clean":
            self.found_title.setText(f"Освобождено {size_text(result.freed)}")
            self.found_caption.setText("Повторите сканирование для актуального списка.")
            self.details_button.hide()
        else:
            self.nav[2].set_badge("")
        self.update_selection(kind)
        self.refresh_history()
        self.message("Очистка остановлена" if result.cancelled else "Очистка завершена",
            f"Освобождено: {size_text(result.freed)}\nУдалено объектов: {result.removed}\nПропущено: {result.skipped}\n\nПодробности сохранены в истории. Пропущенные объекты можно проверить повторным сканированием.")

    # Dialogs --------------------------------------------------------------

    def confirm(self, title, description, action, review_items=()):
        dialog = ui.ContentDialog(self, title, 460)
        text = ui.label(description, "body", wrap=True)
        dialog.body.addWidget(text)
        if review_items:
            listing = QListWidget()
            listing.setFont(font("body"))
            listing.setMaximumHeight(150)
            listing.setMinimumHeight(70)
            listing.addItems([f"{f.label} · {f.registry.get('view')} бит\n{f.path}" if f.kind == "registry"
                              else f"{f.label} · {size_text(f.size)}\n{f.path}" for f in review_items])
            dialog.body.addWidget(listing)
            acknowledgement = ui.CheckBox("Я подтверждаю, что эти программы удалены, а их данные не нужны")
            acknowledgement.setObjectName("registryAcknowledgement")
            dialog.body.addWidget(acknowledgement)
        confirm = dialog.add_button(action, dialog.accept, "accent")
        confirm.setAutoDefault(False)
        cancel = dialog.add_button("Отмена", dialog.reject)
        cancel.setDefault(True)
        if review_items:
            confirm.setEnabled(False)
            acknowledgement.toggled.connect(confirm.setEnabled)
        return dialog.exec() == ui.ContentDialog.DialogCode.Accepted

    def message(self, title, text, error=False):
        dialog = ui.ContentDialog(self, title, 420)
        if error:
            dialog.body.addWidget(ui.InfoBar("", text, "error", closable=False))
        else:
            dialog.body.addWidget(ui.label(text, "body", wrap=True))
        dialog.add_button("OK", dialog.accept, "accent").setDefault(True)
        dialog.exec()

    def text_dialog(self, title, content):
        dialog = ui.ContentDialog(self, title, 560)
        text = QTextEdit()
        text.setFont(font("body"))
        text.setReadOnly(True)
        text.setPlainText(content)
        text.setMinimumHeight(360)
        dialog.body.addWidget(text, 1)
        dialog.add_button("Закрыть", dialog.accept)
        dialog.exec()

    def show_notes(self, kind):
        notes = self.results[kind].notes
        self.text_dialog("Примечания к сканированию" if kind != "leftovers" else "Причины и примечания",
                         "\n\n".join(notes) if notes else "Нет дополнительных примечаний. Работающие приложения, файлы моложе заданного возраста, исключения и ссылки не входят в список очистки.")

    def export_result(self, kind):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить отчёт", f"GetClean-{datetime.now():%Y-%m-%d}.json", "JSON (*.json)")
        if path:
            try:
                self.storage.write_json(Path(path), asdict(self.results[kind]))
                self.message("Отчёт сохранён", path)
            except OSError as error:
                self.message("Не удалось сохранить отчёт", str(error), True)

    def refresh_history(self):
        if not hasattr(self, "history_list"):
            return
        records = self.storage.history()
        self.history_list.clear()
        self.history_records = records
        for record in records:
            item = QListWidgetItem(f"{date_text(record.get('date'))} · {STATUS.get(record.get('status'), 'Неизвестно')}")
            item.setData(Qt.ItemDataRole.UserRole, record)
            self.history_list.addItem(item)
        if not records:
            self.history_list.addItem("История пока пуста. Здесь появятся результаты вашей первой очистки.")
        freed = sum(r.get("freed", 0) for r in records)
        self.freed_value.setText(size_text(freed))
        self.freed_caption.setText(f"за {count_text(len(records), CLEANUPS)}" if records else "Очистки ещё не было")
        if records:
            try:
                date = datetime.fromisoformat(records[0]["date"]).astimezone()
                self.last_value.setText(f"{date.day} {MONTHS[date.month - 1]}")
                self.last_caption.setText(f"в {date:%H:%M} · освобождено {size_text(records[0].get('freed', 0))}")
            except (KeyError, ValueError, TypeError):
                pass
        else:
            self.last_value.setText("—")
            self.last_caption.setText("Очистки ещё не было")

    def history_details(self, item):
        row = self.history_list.row(item)
        if row < len(self.history_records):
            self.text_dialog("Подробности операции", json.dumps(self.history_records[row], ensure_ascii=False, indent=2))

    def open_history_folder(self):
        path = self.storage.root / "history"
        try:
            path.mkdir(parents=True, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        except OSError as error:
            self.message("Папка недоступна", str(error), True)

    def restore_registry(self):
        backups = []
        for record in self.storage.history():
            for recorded in record.get("backups", []):
                try:
                    path = str(self.storage.backup_path(recorded))
                    data = json.loads(Path(path).read_text(encoding="utf-8"))
                    backups.append((f"{data.get('label', 'Запись')} · {date_text(record.get('date'))}\n{data['hive']} · {data.get('view', '?')} бит", path))
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        if not backups:
            self.message("Нет резервных копий", "Копии появляются после удаления записей реестра через GetClean.")
            return
        dialog = ui.ContentDialog(self, "Восстановить запись реестра?", 480)
        dialog.body.addWidget(ui.label("Выберите запись. Существующая запись не будет перезаписана.", "body", "secondary", True))
        listing = QListWidget()
        listing.setFont(font("body"))
        listing.setMinimumHeight(160)
        listing.addItems([name for name, _ in backups])
        listing.setCurrentRow(0)
        dialog.body.addWidget(listing, 1)
        restore = dialog.add_button("Восстановить", dialog.accept, "accent")
        dialog.add_button("Отмена", dialog.reject).setDefault(True)
        listing.currentRowChanged.connect(lambda row: restore.setEnabled(row >= 0))
        if dialog.exec() != ui.ContentDialog.DialogCode.Accepted or listing.currentRow() < 0:
            return
        path = backups[listing.currentRow()][1]
        self.launch(lambda cancel, progress: self.engine.registry.restore(path), lambda _: self.message("Запись восстановлена", "Значения реестра восстановлены из резервной копии."), "Восстановление реестра")

    def refresh_databases(self):
        for key, info in DATABASES.items():
            found = self.engine.rules.file(key)
            self.database_reset[key].setVisible(found is not None and not found[1])
            self.database_checks[key].setVisible(found is not None)
            self.database_import[key].setText("Заменить…" if found is not None else "Добавить…")
            if found is None:
                text = "Не добавлена · " + info.description
            else:
                database = self.engine.rules.load([key])[0]
                origin = "Встроенная" if found[1] else "Ваш файл"
                if database.error:
                    text = f"{origin} · не читается: {database.error}"
                else:
                    text = f"{origin}{' · версия ' + database.version if database.version else ''} · {count_text(len(database.entries), RULES)}"
                    if not database.trusted:
                        text += " · только папки профиля"
            self.database_status[key].setText(text)

    def import_database(self, key):
        info = DATABASES[key]
        path, _ = QFileDialog.getOpenFileName(self, f"Импорт {info.filename}", str(Path.home()), "Базы правил (*.ini);;Все файлы (*)")
        if not path:
            return
        if info.dangerous and not self.confirm(f"Добавить {info.filename}?", "Авторы Winapp3 предупреждают: эти правила агрессивны и могут "
                                                "повредить программы или Windows. GetClean не отмечает их находки сам; проверяйте каждую.", "Добавить"):
            return
        try:
            database = self.engine.rules.install(key, Path(path), self.storage.write_bytes)
            stored = self.storage.read_settings()
            enabled = [k for k in DATABASES if k in stored["databases"] or k == key]
            self.storage.save_settings({**stored, "databases": enabled})
            self.settings["databases"] = enabled
            self.database_checks[key].setChecked(True)
        except (OSError, ValueError) as error:
            self.message("Не удалось импортировать базу", str(error), True)
            return
        self.refresh_databases()
        self.refresh_rules_summary()
        self.message("База добавлена", f"{info.filename}: {count_text(len(database.entries), RULES)}. Они будут учтены при следующем сканировании категории «Базы правил».")

    def remove_database(self, key):
        try:
            self.engine.rules.remove(key)
        except OSError as error:
            self.message("Не удалось удалить файл", str(error), True)
        self.refresh_databases()
        self.refresh_rules_summary()

    def update_exclusions_text(self, *_):
        count = self.exclusions.count()
        self.exclusions_expander.card.set_description(
            f"{count_text(count, ('папка', 'папки', 'папок'))} не сканируются и не очищаются" if count
            else "Эти папки и всё внутри них не сканируются и не очищаются")

    def add_exclusion(self):
        path = QFileDialog.getExistingDirectory(self, "Исключить папку")
        if path and path not in [self.exclusions.item(i).text() for i in range(self.exclusions.count())]:
            self.exclusions.addItem(path)

    def remove_exclusion(self):
        row = self.exclusions.currentRow()
        if row >= 0:
            self.exclusions.takeItem(row)

    def save_settings(self):
        self.settings["age_hours"] = self.age.value()
        self.settings["exclusions"] = [self.exclusions.item(i).text() for i in range(self.exclusions.count())]
        self.settings["large_mb"] = self.large_size.value()
        self.settings["databases"] = [key for key, checkbox in self.database_checks.items() if checkbox.isChecked()]
        try:
            self.storage.save_settings(self.settings)
            self.settings_notice.setText("Сохранено. Применится к следующей операции.")
            self.refresh_rules_summary()
        except OSError as error:
            self.message("Не удалось сохранить настройки", str(error), True)

    def closeEvent(self, event: QCloseEvent):
        if self.pro_dialog is not None and self.pro_dialog.is_busy:
            event.ignore()
            return
        if self.busy:
            self.closing = True
            self.cancel_operation()
            event.ignore()
        else:
            event.accept()


def main():
    parser = argparse.ArgumentParser(description="GetClean for Windows")
    parser.add_argument("--screenshot", type=Path, help="Save a screenshot and exit without scanning or cleaning")
    parser.add_argument("--page", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--data-dir", type=Path, help="Override application data directory")
    parser.add_argument("--license-test-config", type=Path, help="Explicitly enable test licensing using a public configuration file")
    parser.add_argument("--elevated", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.data_dir is None and args.screenshot is None:
        # Before UAC: the unelevated user owns the old SCleaner folder and passes the result on.
        args.data_dir = migrate_legacy_data(data_directory())
    try:
        elevation_options = {"screenshot": args.screenshot is not None, "elevated": args.elevated}
        if args.license_test_config:
            elevation_options["license_test_config"] = args.license_test_config
        if not ensure_admin(args.data_dir, **elevation_options):
            return 0
    except OSError as error:
        if getattr(error, "winerror", None) != 1223:  # UAC cancellation closes the launcher quietly.
            error_app = QApplication(sys.argv[:1])
            QMessageBox.critical(None, "GetClean", f"Не удалось запустить GetClean от имени администратора.\n\n{error}")
        return 1
    app = QApplication(sys.argv[:1])
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and os.name == "nt":
        for name in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "SegUIVar.ttf"):
            QFontDatabase.addApplicationFont(str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts" / name))
    app.setApplicationName("GetClean")
    app.setOrganizationName("GetClean")
    app.setStyle("Fusion")
    app.setFont(font("body"))
    storage = Storage(args.data_dir)
    lock = None
    if not args.screenshot:
        try:
            storage.root.mkdir(parents=True, exist_ok=True)
            # The data folder belongs to the unelevated user; refuse a planted junction before writing to it.
            if has_link_ancestor(storage.root, stop=storage.root):
                raise OSError("папка данных является ссылкой или точкой подключения")
        except OSError as error:
            QMessageBox.critical(None, "GetClean", f"Не удалось открыть папку данных: {error}")
            return 1
        lock = QLockFile(str(storage.root / "app.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(100):
            QMessageBox.information(None, "GetClean уже открыт", "Используйте уже запущенное окно приложения.")
            return 0
    try:
        license_config = LicenseConfig.test_file(args.license_test_config) if args.license_test_config else None
    except (OSError, LicenseError) as error:
        QMessageBox.critical(None, "Тестовый режим Pro", str(error))
        return 1
    window = MainWindow(storage=storage, license_config=license_config)
    window.show()
    if args.screenshot:
        window.select_page(max(0, min(args.page, SETTINGS_PAGE)))

        def capture():
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            if not window.grab().save(str(args.screenshot)):
                app.exit(1)
            else:
                app.quit()
        QTimer.singleShot(350, capture)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
