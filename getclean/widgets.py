"""Scan results: a grouped WinUI list (category → program → files) over a flat list of findings."""
from __future__ import annotations

from html import escape
import os
from pathlib import Path
import subprocess

from PySide6.QtCore import QAbstractItemModel, QAbstractTableModel, QEvent, QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QDesktopServices, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QLineEdit, QStackedLayout, QStyle, QStyledItemDelegate,
                               QTreeView, QVBoxLayout, QWidget)

from .catalog import category_info
from .fluent import controls as ui
from .fluent.theme import font, rgba
from .i18n import tr
from .models import count_text, size_text
from .safety import windows_directory

ITEM_ROLE = Qt.ItemDataRole.UserRole + 1
NODE_ROLE = Qt.ItemDataRole.UserRole + 2
GLYPHS = {"browsers": "globe", "apps": "apps", "temp": "document", "system": "developer_board", "orphans": "box",
          "registry": "key", "empty": "folder", "databases": "database", "large": "document"}
FILES = ("файл", "файла", "файлов")
OBJECTS = ("объект", "объекта", "объектов")


class FindingModel(QAbstractTableModel):
    """The findings of one scan; the list the cleanup acts on."""
    selection_changed = Signal()
    HEADERS = ["", "ОБЪЕКТ", "КАТЕГОРИЯ", "РАЗМЕР", "РАСПОЛОЖЕНИЕ"]

    def __init__(self, readonly=False):
        super().__init__()
        self.items = []
        self.readonly = readonly

    def set_items(self, items):
        self.beginResetModel()
        self.items = items
        self.endResetModel()
        self.selection_changed.emit()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return 5

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.HEADERS[section]) if self.HEADERS[section] else ""

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self.items[index.row()]
        column = index.column()
        if role == ITEM_ROLE:
            return item
        if role == Qt.ItemDataRole.CheckStateRole and column == 0 and not self.readonly:
            return Qt.CheckState.Checked if item.selected else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DisplayRole:
            return ["", item.label, category_title(item), size_text(item.size) if has_size(item) else "—", item.path][column]
        if role == Qt.ItemDataRole.ToolTipRole:
            return tooltip(item)
        return None

    def flags(self, index):
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0 and not self.readonly:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role == Qt.ItemDataRole.CheckStateRole and not self.readonly:
            self.items[index.row()].selected = value == Qt.CheckState.Checked.value or value == Qt.CheckState.Checked
            self.dataChanged.emit(index, index, [role])
            self.selection_changed.emit()
            return True
        return False


def category_title(item) -> str:
    return tr("Ручная проверка") if item.needs_review else category_info(item.category, "Крупный файл")[0]


def has_size(item) -> bool:
    return item.kind not in ("registry", "directory")


def tooltip(item) -> str:
    # Names come from the file system and registry: never let Qt render them as rich text.
    return "<p style='white-space:pre-wrap'>" + escape(f"{item.path}\n\n{item.details}".strip()) + "</p>"


class Filter:
    """Which findings are shown: a category and a search query."""

    def __init__(self):
        self.category = ""
        self.query = ""

    def accepts(self, item) -> bool:
        return (not self.category or item.category == self.category) and (not self.query or self.query in (item.path + " " + item.label).casefold())


class Node:
    __slots__ = ("parent", "children", "finding", "key", "title", "subtitle", "glyph", "size", "count", "selected",
                 "selectable", "row", "depth", "sized")

    def __init__(self, parent=None, key=None, title="", glyph="", finding=None, depth=-1):
        self.parent, self.key, self.title, self.glyph, self.finding, self.depth = parent, key, title, glyph, finding, depth
        self.children: list[Node] = []
        self.subtitle = ""
        self.size = self.count = self.selected = self.selectable = self.row = 0
        self.sized = True

    def leaves(self):
        if self.finding is not None:
            yield self.finding
        for child in self.children:
            yield from child.leaves()

    @property
    def state(self):
        if self.selected == 0:
            return Qt.CheckState.Unchecked
        return Qt.CheckState.Checked if self.selected == self.count else Qt.CheckState.PartiallyChecked


class GroupModel(QAbstractItemModel):
    """A tree over the visible findings: grouped by category, then by program and folder."""
    refreshed = Signal()

    def __init__(self, source: FindingModel, view_filter: Filter, levels=("category", "target"), unit=FILES):
        super().__init__()
        self.source, self.filter, self.levels, self.unit = source, view_filter, tuple(levels), unit
        self.root = Node()
        source.selection_changed.connect(self.recount)

    # Building -------------------------------------------------------------

    def visible(self):
        return [item for item in self.source.items if self.filter.accepts(item)]

    def rebuild(self):
        self.beginResetModel()
        root = Node()
        lookup = {}
        for item in self.visible():
            node, path = root, ()
            for depth, level in enumerate(self.levels):
                key = item.category if level == "category" else (item.label, item.root)
                path += (key,)
                child = lookup.get(path)
                if child is None:
                    if level == "category":
                        child = Node(node, key, category_info(key)[0], GLYPHS.get(key, "document"), depth=depth)
                    else:
                        child = Node(node, key, item.label, depth=depth)
                        child.subtitle = item.root
                    lookup[path] = child
                    node.children.append(child)
                node = child
            node.children.append(Node(node, item.id, self.leaf_title(item), finding=item, depth=len(self.levels)))
        self.finish(root)
        self.root = root
        self.endResetModel()
        self.refreshed.emit()

    def leaf_title(self, item):
        if "target" in self.levels and item.root and item.path.startswith(item.root):
            return item.path[len(item.root):].lstrip("\\/") or os.path.basename(item.path)
        return item.label

    def finish(self, node):
        if node.finding is not None:
            node.size = node.finding.size
            node.sized = has_size(node.finding)
            node.count = 1
            self.count_selection(node)
            return
        for child in node.children:
            self.finish(child)
        node.children.sort(key=lambda n: (-n.size, n.title.casefold()))
        for row, child in enumerate(node.children):
            child.row = row
        node.size = sum(c.size for c in node.children)
        node.count = sum(c.count for c in node.children)
        node.sized = any(c.sized for c in node.children)
        if node.depth == 0 and node.children:
            # Program names without profiles: "Google Chrome", not "Google Chrome · Default".
            programs = list(dict.fromkeys(c.title.split(" · ")[0] for c in node.children))
            names = programs[:3]
            more = len(programs) - len(names)
            node.subtitle = ", ".join(names) + (tr(" и ещё {0}", more) if more > 0 else "")
        self.count_selection(node)

    def count_selection(self, node):
        if node.finding is not None:
            node.selected = int(node.finding.selected)
            node.selectable = int(not node.finding.needs_review)
            return
        node.selected = sum(c.selected for c in node.children)
        node.selectable = sum(c.selectable for c in node.children)

    def recount(self):
        def walk(node):
            for child in node.children:
                walk(child)
            self.count_selection(node)
        walk(self.root)
        self.refreshed.emit()

    # Model ----------------------------------------------------------------

    def node(self, index) -> Node:
        return index.internalPointer() if index.isValid() else self.root

    def index(self, row, column, parent=QModelIndex()):
        node = self.node(parent)
        if 0 <= row < len(node.children) and column == 0:
            return self.createIndex(row, 0, node.children[row])
        return QModelIndex()

    def parent(self, index=QModelIndex()):
        if not index.isValid():
            return QModelIndex()
        parent = index.internalPointer().parent
        if parent is None or parent is self.root:
            return QModelIndex()
        return self.createIndex(parent.row, 0, parent)

    def rowCount(self, parent=QModelIndex()):
        return len(self.node(parent).children)

    def columnCount(self, parent=QModelIndex()):
        return 1

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        node = index.internalPointer()
        if role == NODE_ROLE:
            return node
        if role == ITEM_ROLE:
            return node.finding
        if role == Qt.ItemDataRole.DisplayRole:
            return node.title
        if role == Qt.ItemDataRole.ToolTipRole and node.finding is not None:
            return tooltip(node.finding)
        if role == Qt.ItemDataRole.CheckStateRole and not self.source.readonly:
            return node.state
        return None

    def flags(self, index):
        return Qt.ItemFlag.ItemIsEnabled

    def can_check(self, node) -> bool:
        return not self.source.readonly and (node.finding is not None or node.selectable > 0 or node.selected > 0)

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.CheckStateRole or self.source.readonly or not index.isValid():
            return False
        node = index.internalPointer()
        checked = value == Qt.CheckState.Checked or value == Qt.CheckState.Checked.value
        if node.finding is not None:
            node.finding.selected = checked
        else:
            # Like "select all": items that need review are only ever selected one by one.
            for item in node.leaves():
                if not checked or not item.needs_review:
                    item.selected = checked
        self.source.selection_changed.emit()
        return True


class FindingDelegate(QStyledItemDelegate):
    """Paints rows as WinUI cards: a category header with attached rows below it."""
    GAP = 8

    def __init__(self, view: FindingsView):
        super().__init__(view)
        self.view = view

    def grouped(self, model):
        return bool(model.levels)

    def geometry(self, option, index, node):
        model = index.model()
        rect = QRectF(option.rect)
        first_in_block = node.depth == 0 if self.grouped(model) else index.row() == 0
        if self.grouped(model) and node.depth == 0 and index.row() > 0:
            rect.adjust(0, self.GAP, 0, 0)
        elif not first_in_block:
            rect.adjust(0, 1, 0, 0)
        below = self.view.indexBelow(index)
        last_in_block = not below.isValid() or (self.grouped(model) and below.internalPointer().depth == 0)
        return rect.adjusted(0, 0, -1, 0), first_in_block, last_in_block

    def checkbox_rect(self, rect: QRectF, node) -> QRectF:
        return QRectF(rect.left() + 16 + 36 * max(0, node.depth), rect.center().y() - 10, 20, 20)

    def sizeHint(self, option, index):
        node = index.data(NODE_ROLE)
        model = index.model()
        if not self.grouped(model):
            height = 52
        elif node.depth == 0:
            height = 64 + (self.GAP if index.row() > 0 else 0)
        elif node.finding is None or (node.finding is not None and "target" not in model.levels):
            height = 52
        else:
            height = 40
        return QSize(200, height + (0 if node.depth == 0 and self.grouped(model) else 1))

    def paint(self, painter, option, index):
        node = index.data(NODE_ROLE)
        if node is None:
            return
        p = ui.P()
        model = index.model()
        rect, first, last = self.geometry(option, index, node)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        header = self.grouped(model) and node.depth == 0
        expanded = node.children and self.view.isExpanded(index)
        path = ui.rounded(rect.adjusted(.5, .5, -.5, -.5), 4, (first, first, last and not expanded, last and not expanded))
        painter.fillPath(path, rgba(p.card if header or not self.grouped(model) else p.card_secondary))
        if option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillPath(path, rgba(p.subtle_hover))
        painter.setPen(QPen(rgba(p.card_stroke), 1))
        painter.drawPath(path)
        x = rect.left() + 16 + 36 * max(0, node.depth)
        if not model.source.readonly:
            enabled = model.can_check(node) and self.view.isEnabled()
            hover = option.state & QStyle.StateFlag.State_MouseOver and self.checkbox_rect(rect, node).contains(self.view.hover_point)
            ui.paint_check(painter, self.checkbox_rect(rect, node).adjusted(.5, .5, -.5, -.5), node.state, enabled, bool(hover))
            x += 36
        if header or not self.grouped(model):
            glyph = node.glyph or GLYPHS.get(node.finding.category if node.finding else "", "document")
            painter.drawPixmap(QPointF(x, rect.center().y() - 10), ui.icon_pixmap(glyph, p.text, 20, False, painter.device().devicePixelRatioF()))
            x += 36
        right = rect.right() - 16
        if node.children:
            painter.save()
            painter.translate(right - 8, rect.center().y())
            painter.rotate(180 if expanded else 0)
            painter.drawPixmap(QPointF(-8, -8), ui.icon_pixmap("chevron_down", p.text, 16, False, painter.device().devicePixelRatioF()))
            painter.restore()
            right -= 32
        # Size and count on the right.
        size = size_text(node.size) if node.sized else ""
        metrics = QFontMetricsF(font("body_strong"))
        size_width = 0.0
        if node.finding is None:
            count = count_text(node.count, model.unit)
            caption = QFontMetricsF(font("caption"))
            size_width = max(metrics.horizontalAdvance(size), caption.horizontalAdvance(count))
            if size:
                painter.setFont(font("body_strong"))
                painter.setPen(rgba(p.text))
                painter.drawText(QRectF(right - size_width, rect.top(), size_width, rect.height() / 2 + 2),
                                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, size)
                painter.setFont(font("caption"))
                painter.setPen(rgba(p.text_secondary))
                painter.drawText(QRectF(right - size_width, rect.center().y() + 2, size_width, rect.height() / 2 - 2),
                                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, count)
            else:
                painter.setFont(font("caption"))
                painter.setPen(rgba(p.text_secondary))
                painter.drawText(QRectF(right - size_width, rect.top(), size_width, rect.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, count)
        elif size:
            body = QFontMetricsF(font("body"))
            size_width = body.horizontalAdvance(size)
            painter.setFont(font("body"))
            painter.setPen(rgba(p.text_secondary))
            painter.drawText(QRectF(right - size_width, rect.top(), size_width, rect.height()), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, size)
        right -= size_width + (16 if size_width else 0)
        if node.finding is not None and node.finding.needs_review:
            tag = tr("Проверка")
            tag_font = font("caption", 12, 600)
            width = QFontMetricsF(tag_font).horizontalAdvance(tag) + 16
            tag_rect = QRectF(right - width, rect.center().y() - 11, width, 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(rgba(p.caution_bg))
            painter.drawRoundedRect(tag_rect, 4, 4)
            painter.setFont(tag_font)
            painter.setPen(rgba(p.caution))
            painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, tag)
            right -= width + 12
        # Title and subtitle.
        width = max(10.0, right - x)
        subtitle = node.subtitle if node.finding is None else ("" if "target" in model.levels else node.finding.path)
        title_font = font("body_strong" if header else "body")
        painter.setFont(title_font)
        painter.setPen(rgba(p.text))
        title = QFontMetricsF(title_font).elidedText(node.title, Qt.TextElideMode.ElideMiddle if node.finding else Qt.TextElideMode.ElideRight, width)
        if subtitle:
            painter.drawText(QRectF(x, rect.top(), width, rect.height() / 2 + 1), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, title)
            painter.setFont(font("caption"))
            painter.setPen(rgba(p.text_secondary if header else p.text_tertiary))
            elide = Qt.TextElideMode.ElideRight if header else Qt.TextElideMode.ElideMiddle
            painter.drawText(QRectF(x, rect.center().y() + 1, width, rect.height() / 2 - 1), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                             QFontMetricsF(font("caption")).elidedText(subtitle, elide, width))
        else:
            painter.drawText(QRectF(x, rect.top(), width, rect.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        painter.restore()

    def editorEvent(self, event, model, option, index):
        node = index.data(NODE_ROLE)
        if node is None:
            return False
        if event.type() == QEvent.Type.MouseButtonPress:
            return event.button() == Qt.MouseButton.LeftButton
        if event.type() == QEvent.Type.MouseButtonDblClick:
            return node.finding is None
        if event.type() != QEvent.Type.MouseButtonRelease or event.button() != Qt.MouseButton.LeftButton:
            return False
        rect, _, _ = self.geometry(option, index, node)
        if not model.source.readonly and self.checkbox_rect(rect, node).adjusted(-8, -8, 8, 8).contains(event.position()):
            if model.can_check(node):
                model.setData(index, Qt.CheckState.Unchecked if node.state == Qt.CheckState.Checked else Qt.CheckState.Checked,
                              Qt.ItemDataRole.CheckStateRole)
            return True
        if node.children:
            self.view.setExpanded(index, not self.view.isExpanded(index))
            return True
        return False


class FindingsView(QTreeView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.hover_point = QPointF(-1, -1)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setUniformRowHeights(False)
        self.setExpandsOnDoubleClick(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(24)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setFrameShape(QTreeView.Shape.NoFrame)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.viewport().setAutoFillBackground(False)
        self.setAllColumnsShowFocus(False)

    def mouseMoveEvent(self, event):
        self.hover_point = event.position()
        self.viewport().update()
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event):
        index = self.currentIndex()
        model = self.model()
        if index.isValid() and event.key() == Qt.Key.Key_Space and isinstance(model, GroupModel):
            node = index.internalPointer()
            if model.can_check(node):
                model.setData(index, Qt.CheckState.Unchecked if node.state == Qt.CheckState.Checked else Qt.CheckState.Checked,
                              Qt.ItemDataRole.CheckStateRole)
            return
        if index.isValid() and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if model.hasChildren(index):
                self.setExpanded(index, not self.isExpanded(index))
            else:
                self.doubleClicked.emit(index)
            return
        super().keyPressEvent(event)

    def drawBranches(self, painter, rect, index):
        pass


class FindingsTable(QWidget):
    """Category filter, grouped results and an empty state. The page places `search` in its command bar."""

    def __init__(self, readonly=False, categories=(), levels=("category", "target"), unit=FILES,
                 empty_text="Запустите сканирование — здесь появится подробный список.", parent=None):
        super().__init__(parent)
        self.categories = list(categories)
        self.model = FindingModel(readonly)
        self.filter = Filter()
        self.groups = GroupModel(self.model, self.filter, () if readonly else levels, unit)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.search = QLineEdit(self)
        self.search.setFont(font("body"))
        self.search.setPlaceholderText(tr("Поиск по названию или пути"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(tr("Поиск по названию или пути"))
        self.search.textChanged.connect(self.filter_changed)
        self.selector = ui.SelectorBar()
        self.selector.changed.connect(self.filter_changed)
        self.selector.hide()
        self.selector_keys = [""]
        layout.addWidget(self.selector)
        self.stack = QStackedLayout()
        self.table = FindingsView()
        self.table.setModel(self.groups)
        self.table.setItemDelegate(FindingDelegate(self.table))
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.doubleClicked.connect(self.details)
        self.table.setMinimumHeight(180)
        self.groups.refreshed.connect(self.table.viewport().update)
        self.stack.addWidget(self.table)
        self.placeholder = QWidget()
        column = QVBoxLayout(self.placeholder)
        column.addStretch()
        self.empty_icon = ui.Icon("search" if not readonly else "data_pie", 32, "tertiary")
        column.addWidget(self.empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addSpacing(8)
        self.empty = ui.label(tr(empty_text), "body", "secondary", True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.empty)
        column.addStretch(2)
        self.stack.addWidget(self.placeholder)
        self.stack.setCurrentWidget(self.placeholder)
        layout.addLayout(self.stack, 1)

    @property
    def readonly(self):
        return self.model.readonly

    def set_items(self, items):
        self.model.set_items(items)
        totals = {}
        for item in items:
            totals[item.category] = totals.get(item.category, 0) + item.size
        keys = [k for k in self.categories if k in totals] + sorted(k for k in totals if k not in self.categories)
        self.selector_keys = [""] + keys
        self.selector.set_items([tr("Все · {0}", size_text(sum(totals.values())))] + [category_info(k)[0] for k in keys])
        self.selector.setVisible(not self.readonly and len(keys) > 1)
        self.filter.category = ""
        self.refresh(expand_single=True)
        self.empty.setText(tr("Подходящих объектов не найдено.") if not items else "")

    def refresh(self, expand_single=False):
        expanded = self.expanded_keys()
        self.groups.rebuild()
        top = self.groups.rowCount()
        for row in range(top):
            index = self.groups.index(row, 0)
            node = index.internalPointer()
            if (node.key,) in expanded or (expand_single and top == 1) or (self.filter.query and node.children):
                self.table.setExpanded(index, True)
            for child_row in range(self.groups.rowCount(index)):
                child = self.groups.index(child_row, 0, index)
                if (node.key, child.internalPointer().key) in expanded:
                    self.table.setExpanded(child, True)
        self.stack.setCurrentWidget(self.table if self.groups.rowCount() else self.placeholder)

    def expanded_keys(self):
        keys = set()
        for row in range(self.groups.rowCount()):
            index = self.groups.index(row, 0)
            if self.table.isExpanded(index):
                key = index.internalPointer().key
                keys.add((key,))
                for child_row in range(self.groups.rowCount(index)):
                    child = self.groups.index(child_row, 0, index)
                    if self.table.isExpanded(child):
                        keys.add((key, child.internalPointer().key))
        return keys

    def filter_changed(self, *_):
        self.filter.query = self.search.text().casefold()
        self.filter.category = self.selector_keys[self.selector.current] if self.selector.current < len(self.selector_keys) else ""
        self.refresh()
        if not self.groups.rowCount() and self.model.items:
            self.empty.setText(tr("Ничего не найдено. Измените запрос или категорию."))

    def visible_items(self):
        return self.groups.visible()

    def select_visible(self, selected):
        for item in self.visible_items():
            if selected and item.needs_review:
                continue
            item.selected = selected
        if self.model.items:
            self.model.dataChanged.emit(self.model.index(0, 0), self.model.index(len(self.model.items) - 1, 0))
        self.model.selection_changed.emit()

    def current_item(self, index):
        return index.data(ITEM_ROLE) if index.isValid() else None

    def details(self, index):
        item = self.current_item(index)
        if item:
            dialog = ui.ContentDialog(self, item.label, 480)
            path = ui.label(item.path, "body", "secondary", True)
            path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            dialog.body.addWidget(path)
            if item.details:
                dialog.body.addWidget(ui.InfoBar("", item.details, "warning" if item.needs_review else "info", closable=False))
            dialog.add_button(tr("Закрыть"), dialog.accept)
            dialog.exec()

    def context_menu(self, position):
        index = self.table.indexAt(position)
        node = index.data(NODE_ROLE) if index.isValid() else None
        if node is None:
            return
        menu = ui.make_menu(self)
        item = node.finding
        if item is not None:
            menu.addAction(tr("Скопировать путь"), lambda: QApplication.clipboard().setText(item.path))
            menu.addAction(tr("Сведения"), lambda: self.details(index))
            if item.kind != "registry":
                menu.addAction(tr("Показать в Проводнике"), lambda: reveal(item.path))
        else:
            if not self.readonly and self.groups.can_check(node):
                menu.addAction(tr("Отметить"), lambda: self.groups.setData(index, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole))
                menu.addAction(tr("Снять отметку"), lambda: self.groups.setData(index, Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole))
            if isinstance(node.key, tuple) and node.key[1]:
                folder = node.key[1]
                menu.addSeparator()
                menu.addAction(tr("Скопировать путь"), lambda: QApplication.clipboard().setText(folder))
                menu.addAction(tr("Показать в Проводнике"), lambda: reveal(folder, select=False))
        menu.exec(self.table.viewport().mapToGlobal(position))


def reveal(path, select=True):
    path = Path(path)
    if os.name == "nt":
        # Full path: a bare name is searched in the exe folder first (e.g. Downloads).
        # Quoted: Explorer splits unquoted arguments at commas, which file names may contain.
        explorer = windows_directory() / "explorer.exe"
        subprocess.Popen(f'"{explorer}" /select,"{path}"' if select else f'"{explorer}" "{path}"')
    else:
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent if select else path)))
