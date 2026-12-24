"""A fake voice for tests: silent audio, even word timings, and a transcriber that hears what
was spoken (or mishears it, when told to). No models, no CPU time."""

import hashlib

import numpy as np

from voice.tts import Speech, TimedWord, wav_bytes

SAMPLE_RATE = 8_000
SECONDS_PER_WORD = 0.3


class FakeVoice:
    """Both a TTSProvider and a Transcriber: `words(wav)` returns what `speak` said in that wav."""

    def __init__(self, mishear: dict[str, str] | None = None, fail_on: str | None = None) -> None:
        self.mishear = mishear or {}  # script word -> what the transcriber hears instead
        self.fail_on = fail_on  # narration containing this raises, like a broken engine
        self.spoken: list[str] = []  # every narration spoken, in order
        self.unloaded = 0
        self._heard: dict[str, list[TimedWord]] = {}

    def speak(self, text: str, voice: str, speed: float) -> Speech:
        if self.fail_on and self.fail_on in text:
            raise RuntimeError("The engine broke")
        self.spoken.append(text)
        step = SECONDS_PER_WORD / speed
        words = [TimedWord(word, i * step, (i + 1) * step) for i, word in enumerate(text.split())]
        # A distinct (silent) length per narration, so each wav hashes differently.
        samples = np.zeros(int(len(words) * step * SAMPLE_RATE) + len(text), dtype=np.float32)
        speech = Speech(samples, SAMPLE_RATE, words)
        self._heard[_digest(wav_bytes(speech))] = [
            TimedWord(self.mishear.get(word.text, word.text), word.start, word.end)
            for word in words
        ]
        return speech

    def words(self, wav: bytes) -> list[TimedWord]:
        return self._heard[_digest(wav)]

    def unload(self) -> None:
        self.unloaded += 1


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
