"""Reading aloud and dictation, with a fake speaker, microphone and provider."""

import io
import math
import struct
import threading
import wave
from array import array
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QSettings, Signal

from brainfeeder import providers
from brainfeeder.bridge import recorder as rec
from brainfeeder.bridge.recorder import Recorder
from brainfeeder.bridge.voice import Speaker, VoiceBridge, text_language
from brainfeeder.local_backend import GUEST_USER_ID
from brainfeeder.providers import ProviderError
from brainfeeder.providers.gemini_provider import GeminiProvider
from brainfeeder.providers.openai_provider import OpenAIProvider, OpenRouterProvider
from brainfeeder.services import keystore
from test_guest import guest_env, make_bridges, wait  # noqa: F401  (fixture)


class FakeSpeaker(QObject):
    finished = Signal()
    voices = ("ru", "en")

    def __init__(self):
        super().__init__()
        self.said = []

    def names(self):
        return ["fake"]

    def say(self, text, language):
        self.said.append((text, language))
        return language in self.voices if self.voices else None

    def stop(self):
        pass


class FakeRecorder(QObject):
    level = Signal(float)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.running, self.code, self.seconds, self.peak = False, "", 2.0, 0.5

    def available(self):
        return True

    def start(self):
        self.running = not self.code
        return self.code

    def finish(self):
        self.running = False
        return b"RIFF", self.seconds, self.peak

    def cancel(self):
        self.running = False


@pytest.fixture
def env(guest_env, qt_app, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(VoiceBridge, "_settings", staticmethod(
        lambda: QSettings(str(tmp_path / "voice.ini"), QSettings.Format.IniFormat)))
    _, auth, agent, _, _, chat = make_bridges()
    auth.continueAsGuest(False)
    agent.save("echo", "echo-1", "")
    keystore.set_api_key(GUEST_USER_ID, "echo", "k")
    speaker, mic = FakeSpeaker(), FakeRecorder()
    voice = VoiceBridge(agent, chat, speaker=speaker, recorder=mic)
    errors, texts = [], []
    voice.errorOccurred.connect(lambda code, detail: errors.append(code))
    voice.recognized.connect(texts.append)
    heard = SimpleNamespace(reply="Почему Луна не падает?", used=[], hold=None)

    def recognise(self, wav):
        heard.used.append(self.id)
        if heard.hold:
            heard.hold.wait(5)
        if isinstance(heard.reply, Exception):
            raise heard.reply
        return heard.reply

    monkeypatch.setattr(OpenAIProvider, "transcribe", recognise)
    monkeypatch.setattr(GeminiProvider, "transcribe", recognise)
    yield SimpleNamespace(app=qt_app, voice=voice, agent=agent, chat=chat, auth=auth, speaker=speaker, mic=mic,
                          errors=errors, texts=texts, heard=heard)
    voice.close()


def key(provider):
    keystore.set_api_key(GUEST_USER_ID, provider, "k")


def ask(env, text):
    env.chat.send(text)
    assert wait(env.app, lambda: not env.chat.generating)


def test_language_of_a_text():
    assert text_language("Луна движется по орбите, это видно") == "ru"
    assert text_language("Місяць рухається орбітою") == "uk"
    assert text_language("По-украински Луна — «Місяць», это его старое имя, мы его ещё увидим") == "ru"
    assert text_language("The Moon (Луна) moves") == "en"


def test_reads_an_answer_without_markdown_and_formulas(env):
    missing = []
    env.voice.voiceMissing.connect(missing.append)
    env.voice.speak(7, "**Сила** равна $F = ma$ всегда\n```py\nx = 1\n```")
    assert env.speaker.said == [("Сила равна всегда", "ru")] and env.voice.speakingId == 7
    env.speaker.finished.emit()
    assert env.voice.speakingId == 0
    env.voice.speak(8, "Місяць і Земля")
    env.voice.speak(9, "Її орбіта")
    assert missing == ["uk"]                                # told once
    env.voice.speak(10, "```py\nx = 1\n```")
    assert env.errors == ["nothing_to_read"] and env.voice.speakingId == 0
    env.speaker.voices = ()                                 # e.g. Linux without speech-dispatcher
    env.voice.speak(11, "text")
    assert env.errors[-1] == "no_voices" and env.voice.speakingId == 0


def test_new_answers_are_read_only_when_asked_for(env):
    ask(env, "one")
    assert env.speaker.said == []
    env.voice.setAutoRead(True)
    ask(env, "two")
    assert env.speaker.said == [("echo: two", "en")]
    assert env.voice.speakingId == env.chat.messages.items[-1]["messageId"]
    env.chat.newChat()                                      # another chat: silence
    assert env.voice.speakingId == 0
    env.voice.startRecording()
    assert VoiceBridge(env.agent, env.chat, speaker=FakeSpeaker(), recorder=FakeRecorder()).autoRead


def test_dictation_uses_the_chosen_provider_or_one_with_a_key(env):
    env.voice.startRecording()
    assert env.errors == ["no_voice_key"] and not env.mic.running
    key("gemini")
    assert env.voice.recognizer == "gemini"
    key("openai")
    env.agent.save("gemini", "gemini-3.5-flash", "")        # the chat's own provider goes first
    assert env.voice.recognizer == "gemini"
    env.voice.setProvider("openai")
    env.voice.startRecording()
    assert env.voice.state == "recording" and env.mic.running
    env.voice.finishRecording()
    assert env.voice.state == "recognizing"
    assert wait(env.app, lambda: env.texts)
    assert env.texts == ["Почему Луна не падает?"] and env.heard.used == ["openai"] and env.voice.state == ""


def test_silence_is_not_sent_and_errors_are_shown(env):
    key("openai")
    env.mic.peak = 0.001
    env.voice.startRecording()
    env.voice.finishRecording()
    assert env.errors == ["nothing_heard"] and env.heard.used == [] and env.voice.state == ""
    env.mic.peak = 0.5
    env.heard.reply = ProviderError("no_credits", "pay")
    env.voice.startRecording()
    env.voice.finishRecording()
    assert wait(env.app, lambda: len(env.errors) == 2) and env.errors[-1] == "no_credits"
    env.mic.code = "no_microphone"
    env.voice.startRecording()
    assert env.errors[-1] == "no_microphone" and env.voice.state == ""


def test_cancelled_dictation_gives_no_text(env):
    key("openai")
    env.heard.hold = threading.Event()
    env.voice.startRecording()
    env.voice.finishRecording()
    assert wait(env.app, lambda: env.heard.used)
    env.voice.cancelRecording()
    env.heard.hold.set()
    wait(env.app, lambda: False, timeout=0.3)
    assert env.texts == [] and env.errors == [] and env.voice.state == ""


def test_long_recording_ends_itself_and_sign_out_switches_the_microphone_off(env):
    key("openai")
    env.voice.startRecording()
    env.mic.seconds = rec.MAX_SECONDS
    env.mic.level.emit(0.5)
    assert env.voice.state == "recognizing" and wait(env.app, lambda: env.texts)
    env.mic.seconds = 1
    env.voice.startRecording()
    env.auth.logout()
    assert not env.mic.running and env.voice.state == ""


# --- sound -------------------------------------------------------------------------
def test_pcm_of_any_microphone_becomes_mono_16_bit():
    stereo = struct.pack("<8h", 100, -1, 200, -1, 300, -1, 400, -1)
    assert list(rec.to_mono16(stereo + b"\0", False, 2)) == [100, 200, 300, 400]
    floats = struct.pack("<6f", 0.5, 0.5, 0.5, -1, -1, -2)
    assert list(rec.to_mono16(floats, True, 1, 3)) == [16383, -32767]


def test_wav_and_loudness():
    tone = array("h", (int(16000 * math.sin(i / 5)) for i in range(16000)))
    with wave.open(io.BytesIO(rec.to_wav(tone, 16000))) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()) == (1, 2, 16000, 16000)
    assert rec.loudness(array("h", [0] * 100)) == 0 and 0.7 < rec.loudness(tone) < 1


# --- providers -----------------------------------------------------------------------
def test_openai_and_gemini_requests():
    calls = []

    def create(**kw):
        calls.append(kw)
        return SimpleNamespace(text="hi", candidates=[])

    openai = OpenAIProvider("k")
    openai.client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
    assert openai.transcribe(b"RIFF") == "hi"
    assert calls[0]["model"] == "gpt-transcribe" and calls[0]["file"] == ("speech.wav", b"RIFF", "audio/wav")
    gemini = GeminiProvider("k")
    gemini.client = SimpleNamespace(models=SimpleNamespace(generate_content=create))
    assert gemini.transcribe(b"RIFF") == "hi"
    assert calls[1]["contents"][0].inline_data.mime_type == "audio/wav"
    gemini.client.models.generate_content = lambda **_: SimpleNamespace(text="[silence]\n")
    assert gemini.transcribe(b"RIFF") == ""
    assert not OpenRouterProvider.can_transcribe
    assert {p.id for p in providers.PROVIDERS.values() if p.can_transcribe} == {"openai", "gemini"}


def test_recorder_understands_the_state_of_a_real_source(qt_app):
    """QAudioSource.error() has its own enum type; comparing it with QAudio.Error always said "broken"."""
    from PySide6 import QtMultimedia        # not skipped: on Linux it needs system libraries, see build.yml

    assert Recorder.available() and Speaker.names()
    # the machine may have no sound device, so only the type of the codes is taken from a real source
    codes = type(QtMultimedia.QAudioSource(QtMultimedia.QAudioFormat()).error())
    r = rec.Recorder()
    for code, works in ((codes.NoError, True), (codes.UnderrunError, True), (codes.OpenError, False), (codes.IOError, False)):
        r._source = SimpleNamespace(error=lambda c=code: c)
        assert r._works() is works
    r._source = None
