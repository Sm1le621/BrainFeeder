"""Local UI preferences (language, window translucency) stored in QSettings."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, QSettings, QTranslator, Signal, Slot
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine

from brainfeeder import config
from brainfeeder.platform import windows_effects

LANGUAGES = ("ru", "en")


class SettingsBridge(QObject):
    languageChanged = Signal()
    appearanceChanged = Signal()

    def __init__(self, app: QGuiApplication, engine: QQmlApplicationEngine, parent=None) -> None:
        super().__init__(parent)
        self._app = app
        self._engine = engine
        self._settings = QSettings(config.ORG_NAME, config.APP_NAME)
        self._translator: QTranslator | None = None
        self._window: QWindow | None = None
        lang = str(self._settings.value("ui/language", "ru"))
        self._language = lang if lang in LANGUAGES else "ru"
        self._opacity = float(self._settings.value("ui/opacity", 0.62))
        self._blur = str(self._settings.value("ui/blur", "true")).lower() == "true"
        self._install_translator()

    # --- language ---------------------------------------------------------------
    def _install_translator(self) -> None:
        if self._translator is not None:
            self._app.removeTranslator(self._translator)
            self._translator = None
        if self._language == "en":  # source strings are English
            return
        translator = QTranslator(self)
        qm = config.I18N_DIR / f"brainfeeder_{self._language}.qm"
        if translator.load(str(qm)):
            self._app.installTranslator(translator)
            self._translator = translator

    @Slot(str)
    def setLanguage(self, lang: str) -> None:
        if lang not in LANGUAGES or lang == self._language:
            return
        self._language = lang
        self._settings.setValue("ui/language", lang)
        self._install_translator()
        self._engine.retranslate()
        self.languageChanged.emit()

    language = Property(str, lambda self: self._language, notify=languageChanged)

    # --- appearance -------------------------------------------------------------
    @Slot(float)
    def setOpacity(self, value: float) -> None:
        self._opacity = max(0.3, min(1.0, value))
        self._settings.setValue("ui/opacity", self._opacity)
        self.appearanceChanged.emit()

    @Slot(bool)
    def setBlur(self, enabled: bool) -> None:
        self._blur = enabled
        self._settings.setValue("ui/blur", "true" if enabled else "false")
        self.apply_window_effects()
        self.appearanceChanged.emit()

    opacity = Property(float, lambda self: self._opacity, notify=appearanceChanged)
    blur = Property(bool, lambda self: self._blur, notify=appearanceChanged)
    blurSupported = Property(bool, lambda self: windows_effects.is_supported(), constant=True)

    def attach_window(self, window: QWindow) -> None:
        self._window = window
        self.apply_window_effects()

    def apply_window_effects(self) -> None:
        if self._window is not None:
            windows_effects.apply(int(self._window.winId()), self._blur)
