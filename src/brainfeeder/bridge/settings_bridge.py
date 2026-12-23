"""Local UI preferences (language, window translucency) stored in QSettings."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, QRect, QSettings, QTranslator, Signal, Slot
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine

from brainfeeder import config
from brainfeeder.platform import windows_effects

LANGUAGES = ("ru", "uk", "en")
THEMES = ("light", "dark", "system")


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
        self._transparent = str(self._settings.value("ui/transparent", "true")).lower() == "true"
        theme = str(self._settings.value("ui/theme", "light"))
        self._theme = theme if theme in THEMES else "light"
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

    version = Property(str, lambda self: config.VERSION, constant=True)
    language = Property(str, lambda self: self._language, notify=languageChanged)

    # --- appearance -------------------------------------------------------------
    @Slot(float)
    def setOpacity(self, value: float) -> None:
        self._opacity = max(0.3, min(0.95, value))
        self._settings.setValue("ui/opacity", self._opacity)
        self.appearanceChanged.emit()

    @Slot(bool)
    def setBlur(self, enabled: bool) -> None:
        self._blur = enabled
        self._settings.setValue("ui/blur", "true" if enabled else "false")
        self.apply_window_effects()
        self.appearanceChanged.emit()

    @Slot(bool)
    def setTransparent(self, enabled: bool) -> None:
        self._transparent = enabled
        self._settings.setValue("ui/transparent", "true" if enabled else "false")
        self.apply_window_effects()
        self.appearanceChanged.emit()

    @Slot(str)
    def setTheme(self, theme: str) -> None:
        if theme not in THEMES:
            return
        self._theme = theme
        self._settings.setValue("ui/theme", theme)
        self.appearanceChanged.emit()

    opacity = Property(float, lambda self: self._opacity, notify=appearanceChanged)
    transparent = Property(bool, lambda self: self._transparent, notify=appearanceChanged)
    theme = Property(str, lambda self: self._theme, notify=appearanceChanged)
    blur = Property(bool, lambda self: self._blur, notify=appearanceChanged)
    blurSupported = Property(bool, lambda self: windows_effects.is_supported(), constant=True)

    @Slot(result=QRect)
    def availableGeometry(self) -> QRect:
        """Work area (without the taskbar) of the screen the window is on, in logical pixels."""
        screen = self._window.screen() if self._window is not None else QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    @Slot(int, int, int, int)
    def setWindowGeometry(self, x: int, y: int, w: int, h: int) -> None:
        """One geometry update per animation frame (separate x/width updates make the window jitter)."""
        if self._window is not None:
            self._window.setGeometry(QRect(x, y, w, h))

    @Slot(bool)
    def setRoundedCorners(self, rounded: bool) -> None:
        if self._window is not None:
            windows_effects.set_rounded_corners(int(self._window.winId()), rounded)

    def attach_window(self, window: QWindow) -> None:
        self._window = window
        self.apply_window_effects()

    def apply_window_effects(self) -> None:
        if self._window is not None:
            # Blur only makes sense behind a see-through window
            windows_effects.apply(int(self._window.winId()), self._blur and self._transparent)
