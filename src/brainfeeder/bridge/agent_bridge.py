"""Agent settings, API keys and model lists for QML."""

from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder.bridge import log
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.providers import PROVIDERS, ProviderError, make_provider
from brainfeeder.services import ServiceError, agent, keystore
from brainfeeder.services.prompt_builder import DEFAULT_RULES


class AgentBridge(QObject):
    settingsChanged = Signal()
    keysChanged = Signal()
    modelsChanged = Signal()
    busyChanged = Signal()
    connectionTested = Signal(str, bool, str, str)  # provider, ok, error code, detail/count
    errorOccurred = Signal(str)

    _modelsLoaded = Signal(str, list, str, str)  # provider, models, error code, detail
    _testDone = Signal(str, bool, str, str)

    def __init__(self, auth_bridge: AuthBridge, parent=None) -> None:
        super().__init__(parent)
        self._auth = auth_bridge
        self._api = auth_bridge._backend  # settings live on the server; API keys stay in local keyring
        self._config = agent.AgentConfig(agent.DEFAULT_PROVIDER, agent.DEFAULT_MODEL, "")
        self._models: dict[str, list[str]] = {}
        self._busy: set[str] = set()
        self._keys_version = 0
        self._models_version = 0
        self._busy_version = 0
        self._modelsLoaded.connect(self._on_models_loaded)
        self._testDone.connect(self._on_test_done)
        auth_bridge.userChanged.connect(self.reload)

    # --- state ---------------------------------------------------------------
    @property
    def config(self) -> agent.AgentConfig:
        return self._config

    @Slot()
    def reload(self) -> None:
        user = self._auth.user
        if user is None:
            self._config = agent.AgentConfig(agent.DEFAULT_PROVIDER, agent.DEFAULT_MODEL, "")
        else:
            try:
                self._config = self._api.get_agent()
            except ServiceError as exc:
                self.errorOccurred.emit(exc.code)
            except Exception:  # noqa: BLE001
                log.exception("load agent settings failed")
                self.errorOccurred.emit("unknown")
        self._models.clear()
        self.settingsChanged.emit()
        self._bump_keys()
        self._bump_models()

    def _bump_keys(self) -> None:
        self._keys_version += 1
        self.keysChanged.emit()

    def _bump_models(self) -> None:
        self._models_version += 1
        self.modelsChanged.emit()

    provider = Property(str, lambda self: self._config.provider, notify=settingsChanged)
    model = Property(str, lambda self: self._config.model, notify=settingsChanged)
    rules = Property(str, lambda self: self._config.rules_text, notify=settingsChanged)
    speed = Property(str, lambda self: self._config.speed, notify=settingsChanged)
    defaultRules = Property(str, lambda self: DEFAULT_RULES, constant=True)
    keysVersion = Property(int, lambda self: self._keys_version, notify=keysChanged)
    modelsVersion = Property(int, lambda self: self._models_version, notify=modelsChanged)
    busyVersion = Property(int, lambda self: self._busy_version, notify=busyChanged)

    def _get_providers(self) -> list[dict]:
        return [
            {"id": cls.id, "name": cls.display_name, "keyUrl": cls.key_url}
            for cls in PROVIDERS.values()
        ]

    providers = Property("QVariantList", _get_providers, constant=True)

    @Slot(str, result="QVariantList")
    def modelsFor(self, provider: str) -> list[str]:
        fetched = self._models.get(provider)
        if fetched:
            return fetched
        cls = PROVIDERS.get(provider)
        return list(cls.default_models) if cls else []

    @Slot(str, result="QVariantList")
    def recommendedFor(self, provider: str) -> list[dict]:
        cls = PROVIDERS.get(provider)
        if cls is None:
            return []
        listed = self._models.get(provider) or list(cls.default_models)
        out = []
        for model, tag in cls.recommended:
            # Once the real list is loaded, never recommend a model the account doesn't have
            if (self._models.get(provider) or cls.recommend_only_if_listed) and model not in listed:
                continue
            out.append({"model": model, "tag": tag})
        return out

    @Slot(str, result=bool)
    def hasFetchedModels(self, provider: str) -> bool:
        return bool(self._models.get(provider))

    @Slot(str, result=str)
    def providerName(self, provider: str) -> str:
        cls = PROVIDERS.get(provider)
        return cls.display_name if cls else provider

    @Slot(str, result=bool)
    def isBusy(self, provider: str) -> bool:
        return provider in self._busy

    @Slot(str, str, str)
    def save(self, provider: str, model: str, rules: str) -> None:
        user = self._auth.user
        if user is None:
            return
        try:
            self._config = self._api.save_agent(provider, model, rules)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("save agent settings failed")
            self.errorOccurred.emit("unknown")
            return
        self.settingsChanged.emit()

    @Slot(str)
    def setSpeed(self, speed: str) -> None:
        user = self._auth.user
        if user is None or speed == self._config.speed:
            return
        try:
            self._config = self._api.set_speed(speed)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("save speed failed")
            self.errorOccurred.emit("unknown")
            return
        self.settingsChanged.emit()

    # --- API keys --------------------------------------------------------------
    @Slot(str, result=bool)
    def needsKey(self, provider: str) -> bool:
        cls = PROVIDERS.get(provider)
        return bool(cls and cls.needs_key)

    @Slot(str, result=bool)
    def hasKey(self, provider: str) -> bool:
        """True when the provider can be used: a stored key, or no key needed (local models)."""
        user = self._auth.user
        if user is None:
            return False
        return not self.needsKey(provider) or keystore.has_api_key(user.id, provider)

    def api_key(self, provider: str) -> str | None:
        user = self._auth.user
        if user is None:
            return None
        if not self.needsKey(provider):
            return "local"
        return keystore.get_api_key(user.id, provider)

    def set_models(self, provider: str, models: list[str]) -> None:
        """Used by the local-models bridge after refreshing / downloading."""
        self._models[provider] = list(models)
        self._bump_models()

    @Slot(str, str)
    def saveKey(self, provider: str, key: str) -> None:
        user = self._auth.user
        if user is None or not key.strip():
            return
        try:
            keystore.set_api_key(user.id, provider, key)
        except Exception:  # noqa: BLE001
            log.exception("keyring write failed")
            self.errorOccurred.emit("keyring_error")
            return
        self._bump_keys()

    @Slot(str)
    def deleteKey(self, provider: str) -> None:
        user = self._auth.user
        if user is None:
            return
        keystore.delete_api_key(user.id, provider)
        self._models.pop(provider, None)
        self._bump_keys()
        self._bump_models()

    # --- background calls --------------------------------------------------------
    def _set_busy(self, provider: str, busy: bool) -> None:
        (self._busy.add if busy else self._busy.discard)(provider)
        self._busy_version += 1
        self.busyChanged.emit()

    @Slot(str)
    def refreshModels(self, provider: str) -> None:
        key = self.api_key(provider)
        if not key:
            self.connectionTested.emit(provider, False, "no_api_key", "")
            return
        self._set_busy(provider, True)

        def work() -> None:
            try:
                models = make_provider(provider, key).list_models()
                self._modelsLoaded.emit(provider, models, "", "")
            except ProviderError as exc:
                self._modelsLoaded.emit(provider, [], exc.code, exc.detail)
            except Exception as exc:  # noqa: BLE001
                self._modelsLoaded.emit(provider, [], "unknown", str(exc))

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, list, str, str)
    def _on_models_loaded(self, provider: str, models: list, code: str, detail: str) -> None:
        self._set_busy(provider, False)
        if code:
            self.connectionTested.emit(provider, False, code, detail)
            return
        self._models[provider] = list(models)
        self._bump_models()

    @Slot(str)
    def testConnection(self, provider: str) -> None:
        key = self.api_key(provider)
        if not key:
            self.connectionTested.emit(provider, False, "no_api_key", "")
            return
        self._set_busy(provider, True)

        def work() -> None:
            try:
                count = make_provider(provider, key).test_connection()
                self._testDone.emit(provider, True, "", str(count))
            except ProviderError as exc:
                self._testDone.emit(provider, False, exc.code, exc.detail)
            except Exception as exc:  # noqa: BLE001
                self._testDone.emit(provider, False, "unknown", str(exc))

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, bool, str, str)
    def _on_test_done(self, provider: str, ok: bool, code: str, detail: str) -> None:
        self._set_busy(provider, False)
        self.connectionTested.emit(provider, ok, code, detail)
