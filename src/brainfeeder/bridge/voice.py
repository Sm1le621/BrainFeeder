"""Voice in the chat (`voice` in QML): reading answers aloud and dictating questions.

Reading uses the voices installed in the system (Qt TextToSpeech), free and offline. Dictation records
the microphone and sends the recording to OpenAI or Gemini with the user's own key.
"""

from __future__ import annotations

import re
import sys
import threading

from PySide6.QtCore import Property, QLocale, QObject, QSettings, Signal, Slot

from brainfeeder import config
from brainfeeder.bridge import log
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.recorder import MAX_SECONDS, Recorder
from brainfeeder.providers import PROVIDERS, ProviderError, make_provider
from brainfeeder.services import rich_text

SILENCE = 0.005             # a quieter recording has no speech: don't pay for recognising it
MIN_SECONDS = 0.4
_LOCALES = {"ru": QLocale.Language.Russian, "uk": QLocale.Language.Ukrainian, "en": QLocale.Language.English}


def text_language(text: str) -> str:
    """Language of a text by its letters: Ukrainian, Russian or English."""
    cyrillic = len(re.findall(r"[а-яёіїєґ]", text, re.I))
    if cyrillic < len(re.findall(r"[a-z]", text, re.I)):
        return "en"
    # one quoted Ukrainian word does not make a Russian text Ukrainian
    return "uk" if len(re.findall(r"[іїєґ]", text, re.I)) > len(re.findall(r"[ыэъё]", text, re.I)) else "ru"


class Speaker(QObject):
    """Reads text with the installed voices; picks the engine and the voice for the text's language."""

    finished = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._engines: dict[str, object] = {}
        self._current = None
        self._started = False

    @staticmethod
    def names() -> list[str]:
        try:
            from PySide6.QtTextToSpeech import QTextToSpeech
        except ImportError as exc:
            log.warning("no reading aloud: %s", exc)
            return []
        return [n for n in QTextToSpeech.availableEngines() if n != "mock"]

    def _engine(self, name: str):
        if name not in self._engines:
            from PySide6.QtTextToSpeech import QTextToSpeech

            engine = QTextToSpeech(name, self)
            engine.stateChanged.connect(lambda state, e=engine: self._on_state(e, state))
            self._engines[name] = engine
        return self._engines[name]

    def say(self, text: str, language: str) -> bool | None:
        """False if there is no voice for the language (the text is still read, with the default one);
        None if no engine works at all."""
        self.stop()
        fallback = None
        for name in self.names():
            engine = self._engine(name)
            if engine.state() == engine.state().Error or not engine.availableLocales():
                continue
            fallback = fallback or engine
            locale = next((x for x in engine.availableLocales() if x.language() == _LOCALES[language]), None)
            if locale is not None:
                if engine.locale().language() != locale.language():
                    engine.setLocale(locale)
                self._start(engine, text)
                return True
        if fallback is None:
            return None
        self._start(fallback, text)
        return False

    def _start(self, engine, text: str) -> None:
        self._current, self._started = engine, False
        engine.say(text)

    def _on_state(self, engine, state) -> None:
        if engine is not self._current:
            return
        if state in (state.Speaking, state.Synthesizing):
            self._started = True
        elif state == state.Error or (state == state.Ready and self._started):   # not a late "ready" of stop()
            self._current = None
            self.finished.emit()

    def stop(self) -> None:
        engine, self._current = self._current, None
        if engine is not None:
            engine.stop()


class VoiceBridge(QObject):
    stateChanged = Signal()
    levelChanged = Signal()
    secondsChanged = Signal()
    speakingChanged = Signal()
    settingsChanged = Signal()
    providerChanged = Signal()
    recognized = Signal(str)
    voiceMissing = Signal(str)          # language the system has no voice for (once per language)
    errorOccurred = Signal(str, str)

    _result = Signal(int, str, str, str)    # job, text, error code, detail

    def __init__(self, agent: AgentBridge, chat, parent=None, speaker=None, recorder=None) -> None:
        super().__init__(parent)
        self._agent, self._chat = agent, chat
        self._speaker = speaker or Speaker(self)
        self._recorder = recorder or Recorder(self)
        self._can_speak = bool(self._speaker.names())
        self._can_record = self._recorder.available()
        self._state, self._level, self._seconds = "", 0.0, 0
        self._speaking = 0
        self._job = 0
        self._told: set[str] = set()
        self._chat_id = chat.currentChatId
        s = self._settings()
        self._auto_read = str(s.value("voice/auto_read", "false")).lower() == "true"
        self._provider = str(s.value("voice/provider", ""))

        self._speaker.finished.connect(self._on_spoken)
        self._recorder.level.connect(self._on_level)
        self._recorder.failed.connect(self._on_record_failed)
        self._result.connect(self._on_result)
        chat.answered.connect(self._on_answer)
        chat.chatChanged.connect(self._on_chat_changed)
        chat.branchChanged.connect(lambda _row: self.stopSpeaking())
        chat.generatingChanged.connect(self._on_generating)
        agent.settingsChanged.connect(self.providerChanged)
        agent.keysChanged.connect(self.providerChanged)
        agent._auth.userChanged.connect(self.close)

    @staticmethod
    def _settings() -> QSettings:
        return QSettings(config.ORG_NAME, config.APP_NAME)

    # --- reading aloud ----------------------------------------------------------
    @Slot(int, str)
    def speak(self, message_id: int, text: str) -> None:
        words = rich_text.speech_text(text)
        self.stopSpeaking()
        if not self._can_speak or not words:
            if self._can_speak:
                self.errorOccurred.emit("nothing_to_read", "")
            return
        self._speaking = message_id
        self.speakingChanged.emit()
        language = text_language(words)
        voice = self._speaker.say(words, language)
        if voice is None:
            self._on_spoken()
            self.errorOccurred.emit("no_voices", "")
        elif not voice and language not in self._told:
            self._told.add(language)
            self.voiceMissing.emit(language)

    @Slot()
    def stopSpeaking(self) -> None:
        self._speaker.stop()
        self._on_spoken()

    def _on_spoken(self) -> None:
        if self._speaking:
            self._speaking = 0
            self.speakingChanged.emit()

    def _on_answer(self, message_id: int, text: str) -> None:
        # not over the user's own voice, and silently skip answers that are only code or a widget
        if self._auto_read and not self._state and rich_text.speech_text(text):
            self.speak(message_id, text)

    def _on_chat_changed(self) -> None:
        if self._chat.currentChatId != self._chat_id:
            self._chat_id = self._chat.currentChatId
            self.stopSpeaking()

    def _on_generating(self) -> None:
        if self._chat.generating:
            self.stopSpeaking()

    @Slot(bool)
    def setAutoRead(self, on: bool) -> None:
        self._auto_read = on
        self._settings().setValue("voice/auto_read", "true" if on else "false")
        if not on:
            self.stopSpeaking()
        self.settingsChanged.emit()

    # --- dictation ----------------------------------------------------------------
    def _usable(self) -> list[str]:
        return [p.id for p in PROVIDERS.values() if p.can_transcribe and self._agent.hasKey(p.id)]

    def _recognizer(self) -> str:
        """Provider for the next recording: the chosen one, else the chat's own, else any with a key."""
        usable = self._usable()
        for name in (self._provider, self._agent.config.provider):
            if name in usable:
                return name
        return usable[0] if usable else ""

    @Slot(str)
    def setProvider(self, provider: str) -> None:
        self._provider = provider
        self._settings().setValue("voice/provider", provider)
        self.settingsChanged.emit()
        self.providerChanged.emit()

    @Slot()
    def startRecording(self) -> None:
        if self._state or not self._can_record:
            return
        if not self._recognizer():
            self.errorOccurred.emit("no_voice_key", "")
            return
        self.stopSpeaking()
        code = self._recorder.start()
        if code:
            self.errorOccurred.emit(code, "")
            return
        self._level, self._seconds = 0.0, 0
        self.levelChanged.emit()
        self.secondsChanged.emit()
        self._set_state("recording")

    @Slot()
    def finishRecording(self) -> None:
        if self._state != "recording":
            return
        wav, seconds, peak = self._recorder.finish()
        provider = self._recognizer()
        key = self._agent.api_key(provider) if provider else None
        if seconds < MIN_SECONDS or peak < SILENCE or not key:
            self._set_state("")
            self.errorOccurred.emit("nothing_heard" if key else "no_voice_key", "")
            return
        self._job += 1
        self._set_state("recognizing")
        job = self._job

        def work() -> None:
            try:
                text = make_provider(provider, key).transcribe(wav).strip()
                self._result.emit(job, text, "" if text else "nothing_heard", "")
            except ProviderError as exc:
                log.warning("dictation via %s failed: %s", provider, exc)
                self._result.emit(job, "", exc.code, exc.detail)
            except Exception as exc:  # noqa: BLE001
                log.exception("dictation failed")
                self._result.emit(job, "", "unknown", str(exc))

        threading.Thread(target=work, daemon=True).start()

    @Slot()
    def cancelRecording(self) -> None:
        self._job += 1                  # an answer on its way is ignored
        self._recorder.cancel()
        self._set_state("")

    def _on_result(self, job: int, text: str, code: str, detail: str) -> None:
        if job != self._job or self._state != "recognizing":
            return
        self._set_state("")
        if code:
            self.errorOccurred.emit(code, detail)
        else:
            self.recognized.emit(text)

    def _on_level(self, level: float) -> None:
        self._level = level
        self.levelChanged.emit()
        seconds = int(self._recorder.seconds)
        if seconds != self._seconds:
            self._seconds = seconds
            self.secondsChanged.emit()
        if self._recorder.seconds >= MAX_SECONDS:
            self.finishRecording()

    def _on_record_failed(self, code: str) -> None:
        self._set_state("")
        self.errorOccurred.emit(code, "")

    def _set_state(self, state: str) -> None:
        if state != self._state:
            self._state = state
            self.stateChanged.emit()

    @Slot()
    def close(self) -> None:
        """Another user or the end of the program: silence, and the microphone is off."""
        self.stopSpeaking()
        self.cancelRecording()

    state = Property(str, lambda self: self._state, notify=stateChanged)      # "" | "recording" | "recognizing"
    level = Property(float, lambda self: self._level, notify=levelChanged)
    seconds = Property(int, lambda self: self._seconds, notify=secondsChanged)
    maxSeconds = Property(int, lambda self: MAX_SECONDS, constant=True)
    speakingId = Property(int, lambda self: self._speaking, notify=speakingChanged)
    canSpeak = Property(bool, lambda self: self._can_speak, constant=True)
    canRecord = Property(bool, lambda self: self._can_record, constant=True)
    autoRead = Property(bool, lambda self: self._auto_read, notify=settingsChanged)
    provider = Property(str, lambda self: self._provider, notify=settingsChanged)
    recognizer = Property(str, lambda self: self._recognizer(), notify=providerChanged)
    onWindows = Property(bool, lambda self: sys.platform == "win32", constant=True)
