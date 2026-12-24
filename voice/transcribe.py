"""What a clip actually says, word by word: faster-whisper with word timestamps, on the CPU.

Every clip is transcribed, whichever engine spoke it, so word timings always come from one
place, and a clip that doesn't say its script shows up (see voice/timestamps.py).
"""

import subprocess
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from voice.tts import TimedWord

WHISPER_SAMPLE_RATE = 16_000


class Transcriber(Protocol):
    """Blocking and CPU-heavy: workers call it in a thread."""

    def words(self, wav: bytes) -> list[TimedWord]: ...

    def unload(self) -> None: ...


class WhisperTranscriber:
    """faster-whisper, int8 on the CPU. `small.en` is ~2.5 s per 20 s of speech on an M1 Pro."""

    def __init__(self, model: str = "small.en") -> None:
        self.model = model
        self._whisper: Any = None

    def words(self, wav: bytes) -> list[TimedWord]:
        # No prompt with the script: it would make Whisper "hear" words the clip doesn't say.
        segments, _ = self._load().transcribe(decode_16k(wav), language="en", word_timestamps=True)
        return [
            TimedWord(word.word.strip(), float(word.start), float(word.end))
            for segment in segments
            for word in segment.words or []
        ]

    def unload(self) -> None:
        self._whisper = None

    def _load(self) -> Any:
        if self._whisper is None:
            from faster_whisper import WhisperModel

            self._whisper = WhisperModel(self.model, device="cpu", compute_type="int8")
        return self._whisper


def decode_16k(audio: bytes) -> npt.NDArray[np.float32]:
    """Any audio file as 16 kHz mono floats, decoded by ffmpeg. faster-whisper's own decoder
    (PyAV) breaks on current PyAV releases."""
    command = ["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "f32le", "-ac", "1"]
    raw = subprocess.run(
        [*command, "-ar", str(WHISPER_SAMPLE_RATE), "pipe:1"],
        input=audio,
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)
