import json
import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from gitkeeper.relay import ladder, model_catalog
from gitkeeper.relay.config import ConfigError, validate_models


def _has_saved_ladders(store) -> bool:
    # True when the store holds saved ladders A11's read path would use.
    try:
        saved = json.loads(store.get_setting("autopilot_ladders", ""))
    except ValueError:
        return False
    if not isinstance(saved, dict):
        return False
    try:
        validate_models("review", saved.get("review"))
        validate_models("worker", saved.get("worker"))
    except ConfigError:
        return False
    return True


class SettingsViewModel(QObject):
    """Local-only settings state for the v1 desktop companion."""

    changed = Signal()
    _catalog_loaded = Signal(object, str)

    def __init__(self, store=None, config=None, run=None) -> None:
        super().__init__()
        if (store is None) != (config is None):
            raise TypeError("SettingsViewModel takes store and config together, or neither")
        self._store = store
        self._config = config
        self._run = run
        self._motion_preference = ""
        if config is None:
            self._review = []
            self._worker = []
            self._ladder_source = ""
        else:
            self._review = list(ladder.review_models(config, store))
            self._worker = list(ladder.worker_models(config, store))
            self._ladder_source = "set in the app" if _has_saved_ladders(store) else "config.toml"
        self._catalog: list[str] = []
        self._catalog_error = ""
        self._catalog_loading = False
        self._validation_error = ""
        self._catalog_loaded.connect(self._apply_catalog)

    @Property(str, notify=changed)
    def motion_preference(self) -> str:
        return self._motion_preference

    reviewModels = Property("QVariantList", lambda self: self._rows(self._review), notify=changed)
    workerModels = Property("QVariantList", lambda self: self._rows(self._worker), notify=changed)
    catalogModels = Property("QVariantList", lambda self: list(self._catalog), notify=changed)
    catalogError = Property(str, lambda self: self._catalog_error, notify=changed)
    ladderSource = Property(str, lambda self: self._ladder_source, notify=changed)
    validationError = Property(str, lambda self: self._validation_error, notify=changed)
    autopilotEnabled = Property(bool, lambda self: self._config.autopilot.enabled, notify=changed)

    def _rows(self, models):
        return [{"id": model, "inGoPlan": model in self._catalog} for model in models]

    def _ladder(self, name):
        if name == "review":
            return self._review
        if name == "worker":
            return self._worker
        return None

    @Slot(str)
    def set_motion_preference(self, preference: str) -> None:
        self._motion_preference = preference or ""
        self.changed.emit()

    @Slot(str, str)
    def addModel(self, ladder_name: str, model: str) -> None:
        target = self._ladder(ladder_name)
        if target is None:
            return
        target.append(model)
        self.changed.emit()

    @Slot(str, int)
    def removeModel(self, ladder_name: str, index: int) -> None:
        target = self._ladder(ladder_name)
        if target is None or not 0 <= index < len(target):
            return
        target.pop(index)
        self.changed.emit()

    @Slot(str, int, int)
    def moveModel(self, ladder_name: str, index: int, delta: int) -> None:
        target = self._ladder(ladder_name)
        if target is None:
            return
        to = index + delta
        if 0 <= index < len(target) and 0 <= to < len(target):
            target.insert(to, target.pop(index))
            self.changed.emit()

    @Slot()
    def refreshCatalog(self) -> None:
        if self._catalog_loading:
            return
        self._catalog_loading = True
        threading.Thread(target=self._load_catalog, name="gitkeeper-catalog", daemon=True).start()

    def _load_catalog(self) -> None:
        try:
            catalog = model_catalog.list_models(run=self._run)
        except OSError as error:
            self._catalog_loaded.emit([], str(error))
            return
        self._catalog_loaded.emit(list(catalog.models), catalog.error)

    def _apply_catalog(self, models, error) -> None:
        self._catalog_loading = False
        self._catalog = list(models)
        self._catalog_error = error
        self.changed.emit()

    @Slot()
    def save(self) -> None:
        self._validation_error = ""
        try:
            catalog = model_catalog.Catalog(tuple(self._catalog))
            ladder.save_ladders(self._store, self._review, self._worker, catalog)
        except ConfigError as error:
            self._validation_error = str(error)
        else:
            self._ladder_source = "set in the app"
        self.changed.emit()

    @Slot()
    def resetToConfig(self) -> None:
        ladder.reset_ladders(self._store)
        self._review = list(self._config.autopilot.review_models)
        self._worker = list(self._config.autopilot.worker_models)
        self._ladder_source = "config.toml"
        self._validation_error = ""
        self.changed.emit()
