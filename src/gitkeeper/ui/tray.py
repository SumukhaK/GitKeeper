"""The system-tray icon: the way back to a window that is hidden or behind others."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from gitkeeper.ui.icon import window_icon

SHOW_FALLBACK = "Show GitKeeper"
QUIT_FALLBACK = "Quit GitKeeper"


class TrayIcon(QSystemTrayIcon):
    """Tray presence for the companion window: reveal it, hide it, or quit."""

    message_opened = Signal(str, int)  # What the clicked notification was about.

    def __init__(self, window, translator=None) -> None:
        super().__init__(window_icon())
        self._window = window
        self._translator = translator
        self._target = ("", 0)
        self.setToolTip("GitKeeper")
        self._menu = QMenu()
        self._show = QAction(self._menu)
        self._quit = QAction(self._menu)
        self._menu.addAction(self._show)
        self._menu.addSeparator()
        self._menu.addAction(self._quit)
        self.setContextMenu(self._menu)
        self._show.triggered.connect(self.reveal)
        self._quit.triggered.connect(self.quit)
        self.activated.connect(self._on_activated)
        self.messageClicked.connect(self._open_message)
        self._retranslate()
        if translator is not None:
            translator.changed.connect(self._retranslate)

    def _label(self, key: str, fallback: str) -> str:
        return fallback if self._translator is None else self._translator.strings.get(key, fallback)

    def _retranslate(self) -> None:
        self._show.setText(self._label("tray.show", SHOW_FALLBACK))
        self._quit.setText(self._label("tray.quit", QUIT_FALLBACK))

    def reveal(self) -> None:
        # Not show(): it would also make a maximized window small again.
        self._window.setWindowStates(self._window.windowStates() & ~Qt.WindowState.WindowMinimized)
        self._window.setVisible(True)
        self._window.raise_()
        self._window.requestActivate()

    def notify(self, text: str, repository: str, number: int) -> None:
        self._target = (repository, number)  # A new notification takes the last one's place.
        self.showMessage("GitKeeper", text, self.icon())

    def _open_message(self) -> None:
        self.reveal()
        self.message_opened.emit(*self._target)

    def toggle(self) -> None:
        if self._window.isVisible():
            self._window.hide()
        else:
            self.reveal()

    def quit(self) -> None:
        application = QGuiApplication.instance()
        if application is not None:
            application.quit()

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.reveal()  # Windows sent a click first, and that one has toggled already.
