from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.policy.models import ModelLadder


class SettingsViewModel(QObject):
    """Local-only settings state for the v1 desktop companion."""

    changed = Signal()

    def __init__(self, *, model_ladder: ModelLadder | None = None) -> None:
        super().__init__()
        if model_ladder is not None and not isinstance(model_ladder, ModelLadder):
            raise TypeError("model_ladder must be a ModelLadder or None.")
        self._model_ladder = model_ladder
        self._motion_preference = ""

    @Property(str, notify=changed)
    def opencode_model_id(self) -> str:
        return self._model_ladder.active if self._model_ladder else ""

    @Property("QVariantList", notify=changed)
    def available_models(self) -> list[str]:
        return list(self._model_ladder.entries) if self._model_ladder else []

    @Property(str, notify=changed)
    def next_model_suggestion(self) -> str:
        if self._model_ladder is None:
            return ""
        return self._model_ladder.next_after(self._model_ladder.active) or ""

    @Property(str, notify=changed)
    def motion_preference(self) -> str:
        return self._motion_preference

    @Slot(str)
    def set_motion_preference(self, preference: str) -> None:
        self._motion_preference = preference or ""
        self.changed.emit()
