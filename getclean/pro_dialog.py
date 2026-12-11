"""Free/Pro preview and activation, without gating existing cleanup features."""
from datetime import datetime

from PySide6.QtCore import Qt, QThread, QTimer, Signal, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QLineEdit

from .activation import ActivationClient
from .fluent import controls as ui
from .fluent.theme import font
from .licensing import LicenseError, read_limited


class LicenseTask(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, action, parent):
        super().__init__(parent)
        self.action = action

    def run(self):
        try:
            self.succeeded.emit(self.action())
        except (LicenseError, OSError) as error:
            self.failed.emit(str(error))
        except Exception:
            self.failed.emit("Не удалось завершить активацию. Попробуйте ещё раз.")


class ProDialog(ui.ContentDialog):
    license_changed = Signal()

    def __init__(self, manager, parent=None):
        super().__init__(parent, "", 560)
        self.manager = manager
        self.client = ActivationClient(manager)
        self.task = None
        self.setWindowTitle("GetClean · Free и Pro")
        self.setModal(True)
        heading = QHBoxLayout()
        heading.setSpacing(12)
        heading.addWidget(ui.label("GetClean Free и Pro", "subtitle"), 1)
        self.badge = ui.Tag("Free", "accent")
        heading.addWidget(self.badge)
        self.body.addLayout(heading)
        self.body.addWidget(ui.label("Ручная очистка остаётся бесплатной. Pro готовится к выпуску.", "body", "secondary", True))

        comparison = ui.Card(8)
        grid = QGridLayout(comparison)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(8)
        for col, title in enumerate(("Возможности", "Free", "Pro")):
            grid.addWidget(ui.label(title, "body_strong"), 0, col)
        for row, (name, free, pro) in enumerate([
            ("Очистка и поиск крупных файлов", "Доступно", "Доступно"),
            ("История и восстановление реестра", "Доступно", "Доступно"),
            ("Очистка по расписанию", "—", "В разработке"),
            ("Профили и собственные правила", "—", "В разработке"),
        ], 1):
            for col, text in enumerate((name, free, pro)):
                grid.addWidget(ui.label(text, "body", "secondary" if col else None, True), row, col)
        grid.setColumnStretch(0, 1)
        self.body.addWidget(comparison)
        testing = manager.config.environment == "test"
        self.body.addWidget(ui.InfoBar(
            "Тестовый режим" if testing else "",
            "Деньги не списываются. Проверяем покупку и активацию; новые функции Pro ещё не доступны."
            if testing else "Продажи ещё не открыты. Здесь появится активация Pro после запуска платной версии.",
            "warning" if testing else "info", closable=False))

        self.status = ui.label("", "body", "secondary", True)
        self.body.addWidget(self.status)
        self.body.addWidget(ui.label("Активация лицензии", "body_strong"))
        entry = QHBoxLayout()
        entry.setSpacing(8)
        self.key_input = QLineEdit()
        self.key_input.setFont(font("body"))
        self.key_input.setPlaceholderText("Вставьте тестовый ключ SCT-…" if testing else "Лицензионный ключ")
        self.key_input.setMaxLength(90)
        self.key_input.setClearButtonEnabled(True)
        self.activate_button = ui.button("Активировать", "accent", callback=self.activate)
        entry.addWidget(self.key_input, 1)
        entry.addWidget(self.activate_button)
        self.body.addLayout(entry)
        self.key_input.returnPressed.connect(self.activate)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.buy_button = ui.button("Тестовая покупка" if testing else "Скоро в продаже", icon="premium", callback=self.buy)
        self.check_button = ui.button("Проверить покупку", icon="arrow_sync", callback=self.check_purchase)
        self.import_button = ui.button("Импорт лицензии…", icon="arrow_import", callback=self.import_license)
        for item in (self.buy_button, self.check_button, self.import_button):
            actions.addWidget(item)
        actions.addStretch()
        self.body.addLayout(actions)
        self.notice = ui.label("", "body", "secondary", True)
        self.notice.setMinimumHeight(38)
        self.body.addWidget(self.notice)
        self.device_label = ui.label("", "caption", "tertiary", True)
        if testing:
            try:
                self.device_label.setText("Код этой установки: " + manager.device_id())
            except (LicenseError, OSError) as error:
                self.notice.setText(str(error))
        self.device_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.body.addWidget(self.device_label)
        self.body.addWidget(ui.label("Результаты очистки остаются на этом компьютере.", "caption", "tertiary", True))
        self.close_button = self.add_button("Закрыть", self.reject)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(30000)
        self.refresh()

    @property
    def is_busy(self):
        return self.task is not None

    def refresh(self):
        state = self.manager.state()
        self.badge.setText(state.title)
        self.badge.set_tone("success" if state.is_pro else "accent")
        if state.is_pro:
            until = datetime.fromtimestamp(state.expires_at).strftime("%d.%m.%Y %H:%M") if state.expires_at else "бессрочно"
            self.status.setText(f"Лицензия активна · {until}\nАктивация сохранена. Повторный запуск работает без подключения к серверу.")
        else:
            self.status.setText(state.message or "Сейчас активна бесплатная версия.")
        online = bool(self.manager.config.server_url)
        for item in (self.buy_button, self.check_button, self.activate_button):
            item.setEnabled(online and not self.is_busy)
        self.import_button.setEnabled(bool(self.manager.config.public_keys) and not self.is_busy)
        self.key_input.setEnabled(online and not self.is_busy)
        self.close_button.setEnabled(not self.is_busy)

    def run_task(self, action, on_success, message):
        if self.is_busy:
            return
        self.notice.setText(message)
        self.task = LicenseTask(action, self)
        self.task.succeeded.connect(on_success)
        self.task.failed.connect(self.notice.setText)
        self.task.finished.connect(self.task_finished)
        self.refresh()
        self.task.start()

    def task_finished(self):
        task = self.task
        self.task = None
        task.deleteLater()
        self.refresh()
        self.license_changed.emit()

    def activate(self):
        if not self.manager.config.server_url:
            return
        key = self.key_input.text()
        self.run_task(lambda: self.client.activate(key), lambda _: self.notice.setText("GetClean Pro активирован в тестовом режиме."), "Проверяем лицензию…")

    def buy(self):
        self.run_task(self.client.checkout, self.open_checkout, "Создаём тестовую покупку…")

    def open_checkout(self, url):
        if QDesktopServices.openUrl(QUrl(url)):
            self.notice.setText("Завершите тестовую покупку в браузере, затем нажмите «Проверить покупку».")
        else:
            self.notice.setText("Не удалось открыть браузер. Повторите попытку покупки.")

    def check_purchase(self):
        def complete(key):
            self.key_input.setText(key)
            self.notice.setText("Покупка подтверждена. GetClean Pro активирован в тестовом режиме.")
        self.run_task(self.client.check_purchase, complete, "Проверяем покупку и активируем Pro…")

    def import_license(self):
        path, _ = QFileDialog.getOpenFileName(self, "Подписанная лицензия GetClean", "", "Лицензии (*.gclicense *.sclicense *.json)")
        if path:
            from pathlib import Path
            self.install_file(Path(path))

    def install_file(self, path):
        try:
            self.manager.install(read_limited(path))
            self.notice.setText("Подпись проверена. Тестовая лицензия активирована.")
            self.refresh()
            self.license_changed.emit()
        except (LicenseError, OSError) as error:
            self.notice.setText(str(error))

    def reject(self):
        if not self.is_busy:
            super().reject()

    def closeEvent(self, event):
        if self.is_busy:
            event.ignore()
        else:
            super().closeEvent(event)
