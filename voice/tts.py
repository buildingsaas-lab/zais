"""Text to speech. Every engine is a TTSProvider, so switching voices never touches the timeline.

Kokoro-82M is the default: local, on the CPU, about 0.12× real time, with its own word timings.
"""

import hashlib
import io
import wave
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

DEFAULT_VOICE = "af_heart"
KOKORO_REPO = "hexgrad/Kokoro-82M"
KOKORO_SAMPLE_RATE = 24_000


@dataclass(frozen=True)
class TimedWord:
    """A word as an engine spoke it or a transcriber heard it, in seconds from the clip start."""

    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Speech:
    samples: npt.NDArray[np.float32]  # mono, -1 to 1
    sample_rate: int
    # The engine's own word timings; empty when the engine has none.
    words: list[TimedWord]

    @property
    def duration(self) -> float:
        return len(self.samples) / self.sample_rate


class TTSProvider(Protocol):
    """Blocking and CPU-heavy: workers call it in a thread."""

    def speak(self, text: str, voice: str, speed: float) -> Speech: ...

    def unload(self) -> None:
        """Free the model's memory; the next `speak` loads it again."""
        ...


class KokoroTTS:
    """Kokoro-82M, American English. Loads on first use (a few seconds)."""

    def __init__(self) -> None:
        self._pipeline: Any = None

    def speak(self, text: str, voice: str, speed: float) -> Speech:
        chunks: list[npt.NDArray[np.float32]] = []
        words: list[TimedWord] = []
        offset = 0.0
        # Kokoro speaks long text in chunks; each chunk's timings start at 0.
        for result in self._load()(text, voice=voice, speed=speed):
            if result.audio is None:
                continue
            audio = result.audio.numpy().astype(np.float32)
            chunks.append(audio)
            words += [
                TimedWord(token.text, offset + token.start_ts, offset + token.end_ts)
                for token in result.tokens or []
                if token.start_ts is not None and token.end_ts is not None
            ]
            offset += len(audio) / KOKORO_SAMPLE_RATE
        if not chunks:
            raise ValueError("Kokoro made no audio for this narration")
        return Speech(np.concatenate(chunks), KOKORO_SAMPLE_RATE, words)

    def unload(self) -> None:
        self._pipeline = None

    def _load(self) -> Any:
        if self._pipeline is None:
            from kokoro import KPipeline  # imports torch: only in the worker, only when needed

            self._pipeline = KPipeline(lang_code="a", repo_id=KOKORO_REPO, device="cpu")
        return self._pipeline


def wav_bytes(speech: Speech) -> bytes:
    """16-bit PCM WAV: what browsers play and ffmpeg and HyperFrames read."""
    pcm = (np.clip(speech.samples, -1, 1) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(speech.sample_rate)
        wav.writeframes(pcm.tobytes())
    return buffer.getvalue()


def clip_cache_key(narration: str, provider: str, voice: str, speed: float) -> str:
    """hash(narration + voice + speed): the same key means the same audio."""
    spoken = f"{provider}\n{voice}\n{speed:.2f}\n{narration}"
    return hashlib.sha256(spoken.encode()).hexdigest()
