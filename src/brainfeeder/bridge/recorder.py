"""Microphone recording for dictation: raw PCM turned into a small mono WAV (no codecs needed)."""

from __future__ import annotations

import io
import math
import sys
import wave
from array import array

from PySide6.QtCore import QObject, QTimer, Signal

from brainfeeder.bridge import log

TARGET_RATE = 16_000        # enough for speech recognition
MAX_SECONDS = 300           # 5 minutes: about 10 MB, below the request limits of the providers


def to_mono16(data: bytes, floats: bool, channels: int, step: int = 1) -> array:
    """First channel of interleaved PCM (Int16 or Float) as Int16; every `step` samples become one."""
    samples = array("f" if floats else "h")
    samples.frombytes(data[:len(data) - len(data) % (samples.itemsize * channels)])
    samples = samples[::channels]
    if step > 1:
        samples = [sum(samples[i:i + step]) / step for i in range(0, len(samples) - step + 1, step)]
    if floats:
        return array("h", (int(max(-1.0, min(1.0, s)) * 32767) for s in samples))
    return samples if isinstance(samples, array) else array("h", map(int, samples))


def loudness(samples: array) -> float:
    """0..1 for the level indicator: -60 dB and below is 0."""
    if not samples:
        return 0.0
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768
    return max(0.0, min(1.0, 1 + math.log10(max(rms, 1e-6)) / 3))


def to_wav(samples: array, rate: int) -> bytes:
    if sys.byteorder == "big":
        samples = array("h", samples)
        samples.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())
    return out.getvalue()


class Recorder(QObject):
    """start() → `level` while recording → finish() gives (wav, seconds, peak 0..1)."""

    level = Signal(float)
    failed = Signal(str)       # the device stopped working (unplugged, access denied)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._source = self._io = None
        self._samples = array("h")
        self._rest = b""
        self._floats, self._channels, self._step, self._rate = False, 1, 1, TARGET_RATE
        # polling is simpler than readyRead and behaves the same with every audio system
        self._timer = QTimer(self, interval=50)
        self._timer.timeout.connect(self._read)

    @staticmethod
    def available() -> bool:
        """False if Qt Multimedia can't be loaded (Linux without the PulseAudio or VA-API libraries)."""
        try:
            import PySide6.QtMultimedia  # noqa: F401
        except ImportError as exc:
            log.warning("no dictation: %s", exc)
            return False
        return True

    @property
    def seconds(self) -> float:
        return len(self._samples) / self._rate

    def start(self) -> str:
        """Error code, or "" when the recording is running."""
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

        self.cancel()
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            return "no_microphone"
        fmt = QAudioFormat()
        fmt.setSampleRate(TARGET_RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):
            fmt = device.preferredFormat()
            if fmt.sampleFormat() not in (QAudioFormat.SampleFormat.Int16, QAudioFormat.SampleFormat.Float):
                fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._floats = fmt.sampleFormat() == QAudioFormat.SampleFormat.Float
        self._channels = max(1, fmt.channelCount())
        self._step = max(1, fmt.sampleRate() // TARGET_RATE)
        self._rate = fmt.sampleRate() // self._step
        self._samples, self._rest = array("h"), b""
        self._source = QAudioSource(device, fmt, self)
        self._io = self._source.start()
        if self._io is None or not self._works():
            self.cancel()
            return "microphone_failed"
        self._timer.start()
        return ""

    def _works(self) -> bool:
        # by name: error() gives QtAudio.Error, which is never equal to the members of QAudio.Error
        return self._source.error().name in ("NoError", "UnderrunError")

    def _read(self) -> None:
        self._take()
        if self._source is None:         # `level` made the bridge finish the recording
            return
        if not self._works():
            self.cancel()
            self.failed.emit("microphone_failed")

    def _take(self, last: bool = False) -> None:
        data = self._rest + bytes(self._io.readAll())
        frame = (4 if self._floats else 2) * self._channels * self._step
        whole = len(data) - len(data) % frame
        self._rest = data[whole:]
        if whole:
            chunk = to_mono16(data[:whole], self._floats, self._channels, self._step)
            self._samples.extend(chunk)
            if not last:
                self.level.emit(loudness(chunk))

    def finish(self) -> tuple[bytes, float, float]:
        if self._io is not None:
            self._take(last=True)
        samples, rate = self._samples, self._rate
        self.cancel()
        peak = max(max(samples), -min(samples)) / 32768 if samples else 0.0
        return to_wav(samples, rate), len(samples) / rate, peak

    def cancel(self) -> None:
        self._timer.stop()
        if self._source is not None:
            self._source.stop()
            self._source.deleteLater()
        self._source = self._io = None
        self._samples, self._rest = array("h"), b""
