"""English interface: every string has a translation, and the English window shows no Russian text."""
import ast
import os
from pathlib import Path
import re
from string import Formatter
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLabel, QLineEdit, QWidget

from getclean import app as app_module
from getclean.appearance import THEMES, make_accent_dialog
from getclean.catalog import CATEGORIES, CHROMIUM
from getclean.i18n import LANGUAGES, language, set_language, tr
from getclean.locale_en import EN
from getclean.models import Finding, ScanResult, count_text, number_text, size_text
from getclean.rules import DATABASES, SECTIONS
from getclean.storage import Storage
from getclean.widgets import FindingModel, FindingsTable

APP = QApplication.instance() or QApplication([])
SOURCE = Path(__file__).resolve().parents[1] / "getclean"
CYRILLIC = re.compile("[А-Яа-яЁё]")
# Shown in both languages on purpose, so the setting can be found whatever the current language.
BILINGUAL = {"Язык · Language", *LANGUAGES.values()}


def literal_keys():
    keys = set()
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                keys.add(node.args[0].value)
    return keys


def static_keys():
    """Russian strings kept in constants and translated where they are shown."""
    keys = {title for title, _ in app_module.PAGES} | set(app_module.STATUS.values()) | {"Неизвестно"} | set(THEMES.values())
    for title, description, _ in CATEGORIES.values():
        keys |= {title, description}
    keys |= {info.description for info in DATABASES.values()}
    keys |= {label for _, label, _, _ in CHROMIUM} | set(SECTIONS.values()) | {"Крупный файл", "Другое"}
    keys |= {header for header in FindingModel.HEADERS if header}
    keys.add(FindingsTable.__init__.__defaults__[-2])  # the default empty-list text
    return {key for key in keys if CYRILLIC.search(key)}


def fields(text):
    return sorted((name, spec) for _, name, spec, _ in Formatter().parse(text) if name is not None)


class CatalogTest(unittest.TestCase):
    def test_every_string_has_an_english_translation(self):
        used = literal_keys() | static_keys()
        self.assertEqual(sorted(k for k in used if CYRILLIC.search(k) and k not in EN), [])
        self.assertEqual(sorted(k for k in EN if k not in used), [], "unused translations")

    def test_translations_keep_placeholders_and_are_english(self):
        for key, value in EN.items():
            with self.subTest(key=key):
                self.assertEqual(fields(key), fields(value))
                self.assertIsNone(CYRILLIC.search(value))


class EnglishTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_language, language())
        set_language("en")

    def test_numbers_sizes_and_plurals(self):
        self.assertEqual(size_text(3.8 * 1024 ** 3), "3.8 GB")
        self.assertEqual(size_text(1024 ** 3), "1 GB")
        self.assertEqual(size_text(512), "512 B")
        self.assertEqual(number_text(12483), "12,483")
        self.assertEqual(count_text(1, ("файл", "файла", "файлов")), "1 file")
        self.assertEqual(count_text(22, ("объект", "объекта", "объектов")), "22 items")
        self.assertEqual(tr("Выбрано {0}", "3 items"), "3 items selected")

    def test_window_has_no_russian_text(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        window = app_module.MainWindow(Storage(Path(temp.name)))
        self.addCleanup(window.close)
        findings = [Finding("browsers", "Google Chrome · Default", r"C:\Cache\a", 2048, root=r"C:\Cache"),
                    Finding("browsers", "Microsoft Edge · Default", r"C:\Edge\b", 4096, root=r"C:\Edge"),
                    Finding("temp", tr("Временные файлы пользователя"), r"C:\Temp\c", 1024, root=r"C:\Temp")]
        window.scan_done("clean", ScanResult(findings=findings, notes=[tr("Недоступно: {0} ({1})", r"C:\X", "denied")]))
        window.scan_done("leftovers", ScanResult(findings=[
            Finding("registry", "Tool", r"HKEY_LOCAL_MACHINE\SOFTWARE\Tool", kind="registry", selected=False,
                    registry={"kind": "software", "view": 64, "review_required": True})]))
        dialog = make_accent_dialog("system", window)
        self.addCleanup(dialog.close)
        texts = [window.windowTitle()]
        for widget in [*window.findChildren(QWidget), *dialog.findChildren(QWidget)]:
            texts += [widget.toolTip(), widget.accessibleName()]
            if isinstance(widget, (QLabel, QAbstractButton)):
                texts.append(widget.text())
            if isinstance(widget, QLineEdit):
                texts.append(widget.placeholderText())
            if isinstance(widget, QComboBox):
                texts += [widget.itemText(i) for i in range(widget.count())]
            for name in ("on_text", "off_text", "prefix", "suffix"):
                value = getattr(widget, name, None)
                texts.append(value() if callable(value) else value)
        for table in (window.clean_table, window.left_table):
            nodes = [table.groups.root]
            while nodes:
                node = nodes.pop()
                texts += [node.title, node.subtitle]
                nodes += node.children
        russian = sorted({t for t in texts if isinstance(t, str) and CYRILLIC.search(t) and t not in BILINGUAL})
        self.assertEqual(russian, [])


if __name__ == "__main__":
    unittest.main()
