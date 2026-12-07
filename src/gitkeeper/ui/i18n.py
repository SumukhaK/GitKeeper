"""Runtime translations for the GitKeeper interface.

QML binds to ``i18n.strings`` and ``i18n.language``, and the choice is kept in the
store's settings table so the next start opens in the same language.
"""

from PySide6.QtCore import Property, QObject, Signal, Slot

ENGLISH = "en"
LANGUAGE_SETTING = "language"

LANGUAGES = (
    (ENGLISH, "English"),
    ("es", "Español"),
    ("fr", "Français"),
    ("de", "Deutsch"),
    ("zh", "简体中文"),
)

_ENGLISH = {
    "app.tagline": "Your local PR companion",
    "home.hint": "Click the fox to open the panel",
    "home.start": "Start",
    "home.stop": "Stop",
    "home.auth": "Auth",
    "home.signedIn": "Signed in",
    "home.signedOut": "Not signed in",
    "home.authUnchecked": "Auth not checked yet.",
    "home.queue": "queue {n}",
    "home.autoFollowOn": "Auto-follow on",
    "home.autoFollowOff": "Auto-follow off",
    "home.signInCommands": "Sign-in commands",
    "home.openTerminal": "Open terminal",
    "home.thirdRetry": "Third retry (runs locally)",
    "home.runRetry": "Run retry",
    "home.noActivity": "No activity yet.",
    "reviews.unavailable": "reviews unavailable",
    "reviews.none": "no reviews waiting",
    "reviews.one": "{n} review waiting",
    "reviews.many": "{n} reviews waiting",
    "nav.home": "Home",
    "nav.reviews": "Reviews",
    "nav.settings": "Settings",
    "panel.close": "Close",
    "queue.empty": "queue empty",
    "queue.one": "1 review",
    "queue.many": "{n} reviews",
    "settings.language": "Language",
}

_SPANISH = {
    "app.tagline": "Tu compañero local de PR",
    "home.hint": "Haz clic en el zorro para abrir el panel",
    "home.start": "Iniciar",
    "home.stop": "Detener",
    "home.auth": "Acceso",
    "home.signedIn": "Sesión iniciada",
    "home.signedOut": "Sesión no iniciada",
    "home.authUnchecked": "Acceso sin comprobar.",
    "home.queue": "cola {n}",
    "home.autoFollowOn": "Seguimiento activo",
    "home.autoFollowOff": "Seguimiento inactivo",
    "home.signInCommands": "Comandos de acceso",
    "home.openTerminal": "Abrir terminal",
    "home.thirdRetry": "Tercer intento (en local)",
    "home.runRetry": "Ejecutar intento",
    "home.noActivity": "Aún no hay actividad.",
    "reviews.unavailable": "revisiones no disponibles",
    "reviews.none": "no hay revisiones pendientes",
    "reviews.one": "{n} revisión pendiente",
    "reviews.many": "{n} revisiones pendientes",
    "nav.home": "Inicio",
    "nav.reviews": "Revisiones",
    "nav.settings": "Ajustes",
    "panel.close": "Cerrar",
    "queue.empty": "cola vacía",
    "queue.one": "1 revisión",
    "queue.many": "{n} revisiones",
    "settings.language": "Idioma",
}

_FRENCH = {
    "app.tagline": "Votre compagnon local pour les PR",
    "home.hint": "Cliquez sur le renard pour ouvrir le panneau",
    "home.start": "Démarrer",
    "home.stop": "Arrêter",
    "home.auth": "Connexion",
    "home.signedIn": "Connecté",
    "home.signedOut": "Non connecté",
    "home.authUnchecked": "Connexion non vérifiée.",
    "home.queue": "file {n}",
    "home.autoFollowOn": "Suivi auto activé",
    "home.autoFollowOff": "Suivi auto désactivé",
    "home.signInCommands": "Commandes de connexion",
    "home.openTerminal": "Ouvrir le terminal",
    "home.thirdRetry": "Troisième essai (en local)",
    "home.runRetry": "Lancer l'essai",
    "home.noActivity": "Aucune activité pour l'instant.",
    "reviews.unavailable": "revues indisponibles",
    "reviews.none": "aucune revue en attente",
    "reviews.one": "{n} revue en attente",
    "reviews.many": "{n} revues en attente",
    "nav.home": "Accueil",
    "nav.reviews": "Revues",
    "nav.settings": "Réglages",
    "panel.close": "Fermer",
    "queue.empty": "file vide",
    "queue.one": "1 revue",
    "queue.many": "{n} revues",
    "settings.language": "Langue",
}

_GERMAN = {
    "app.tagline": "Dein lokaler PR-Begleiter",
    "home.hint": "Klicke auf den Fuchs, um das Panel zu öffnen",
    "home.start": "Starten",
    "home.stop": "Stoppen",
    "home.auth": "Anmeldung",
    "home.signedIn": "Angemeldet",
    "home.signedOut": "Nicht angemeldet",
    "home.authUnchecked": "Anmeldung noch nicht geprüft.",
    "home.queue": "Warteschlange {n}",
    "home.autoFollowOn": "Auto-Follow an",
    "home.autoFollowOff": "Auto-Follow aus",
    "home.signInCommands": "Anmeldebefehle",
    "home.openTerminal": "Terminal öffnen",
    "home.thirdRetry": "Dritter Versuch (lokal)",
    "home.runRetry": "Versuch starten",
    "home.noActivity": "Noch keine Aktivität.",
    "reviews.unavailable": "Reviews nicht verfügbar",
    "reviews.none": "keine Reviews in der Warteschlange",
    "reviews.one": "{n} Review wartet",
    "reviews.many": "{n} Reviews warten",
    "nav.home": "Start",
    "nav.reviews": "Reviews",
    "nav.settings": "Einstellungen",
    "panel.close": "Schließen",
    "queue.empty": "Warteschlange leer",
    "queue.one": "1 Review",
    "queue.many": "{n} Reviews",
    "settings.language": "Sprache",
}

_CHINESE = {
    "app.tagline": "你的本地 PR 助手",
    "home.hint": "点击狐狸打开面板",
    "home.start": "开始",
    "home.stop": "停止",
    "home.auth": "登录",
    "home.signedIn": "已登录",
    "home.signedOut": "未登录",
    "home.authUnchecked": "尚未检查登录状态。",
    "home.queue": "队列 {n}",
    "home.autoFollowOn": "自动跟随已开启",
    "home.autoFollowOff": "自动跟随已关闭",
    "home.signInCommands": "登录命令",
    "home.openTerminal": "打开终端",
    "home.thirdRetry": "第三次重试（本地）",
    "home.runRetry": "运行重试",
    "home.noActivity": "暂无活动。",
    "reviews.unavailable": "审查不可用",
    "reviews.none": "没有待处理的审查",
    "reviews.one": "{n} 个审查待处理",
    "reviews.many": "{n} 个审查待处理",
    "nav.home": "主页",
    "nav.reviews": "审查",
    "nav.settings": "设置",
    "panel.close": "关闭",
    "queue.empty": "队列为空",
    "queue.one": "1 个审查",
    "queue.many": "{n} 个审查",
    "settings.language": "语言",
}

_CATALOGUES = {
    ENGLISH: _ENGLISH,
    "es": _SPANISH,
    "fr": _FRENCH,
    "de": _GERMAN,
    "zh": _CHINESE,
}


class Translator(QObject):
    """Holds the chosen language and the catalogue QML binds to."""

    changed = Signal()

    def __init__(self, store=None, *, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._store = store
        saved = store.get_setting(LANGUAGE_SETTING, ENGLISH) if store is not None else ENGLISH
        self._language = saved if saved in _CATALOGUES else ENGLISH
        self._labels = [label for _, label in LANGUAGES]

    @Property(str, notify=changed)
    def language(self) -> str:
        return self._language

    @language.setter
    def language(self, code: str) -> None:
        self.set_language(code)

    @Slot(str)
    def set_language(self, code: str) -> None:
        code = code if code in _CATALOGUES else ENGLISH
        if code == self._language:
            return
        self._language = code
        if self._store is not None:
            self._store.set_setting(LANGUAGE_SETTING, code)
        self.changed.emit()

    @Slot(int)
    def select_language(self, index: int) -> None:
        if 0 <= index < len(LANGUAGES):
            self.set_language(LANGUAGES[index][0])

    @Property(int, notify=changed)
    def languageIndex(self) -> int:
        return [code for code, _ in LANGUAGES].index(self._language)

    @Property("QStringList", notify=changed)
    def languageLabels(self) -> list[str]:
        return self._labels

    @Property("QVariantMap", notify=changed)
    def strings(self) -> dict[str, str]:
        catalogue = _CATALOGUES[self._language]
        return {key: catalogue.get(key, text) for key, text in _ENGLISH.items()}
