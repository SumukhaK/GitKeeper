from PySide6.QtCore import Property, QObject, Signal, Slot


class SettingsViewModel(QObject):
    """Local-only settings state for the v1 desktop companion."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._motion_preference = ""

    @Property(str, notify=changed)
    def motion_preference(self) -> str:
        return self._motion_preference

    @Slot(str)
    def set_motion_preference(self, preference: str) -> None:
        self._motion_preference = preference or ""
        self.changed.emit()
