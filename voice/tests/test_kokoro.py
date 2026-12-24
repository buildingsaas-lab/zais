"""Kokoro and faster-whisper for real, on the CPU. Opt-in: `uv run pytest -m tts`.

Run it whenever Kokoro, faster-whisper or torch changes. The models load from the Hugging Face
cache (downloaded on the first run).
"""

import pytest

from voice.timestamps import MIN_HEARD_SHARE, check_timings, heard_share, script_words, word_timings
from voice.transcribe import WhisperTranscriber
from voice.tts import DEFAULT_VOICE, KokoroTTS, wav_bytes

pytestmark = pytest.mark.tts

NARRATION = (
    "A checkpoint saves the graph's state after every step. When the server restarts, the run "
    "picks up exactly where it stopped, so nobody has to start again."
)


def test_kokoro_speaks_and_whisper_times_every_word() -> None:
    speech = KokoroTTS().speak(NARRATION, DEFAULT_VOICE, speed=1.0)
    words = script_words(NARRATION)

    assert 5 < speech.duration < 20
    assert len(speech.words) >= len(words)  # Kokoro times every word (and the punctuation)

    heard = WhisperTranscriber().words(wav_bytes(speech))
    timings = word_timings(words, heard, speech.words, speech.duration)

    check_timings(timings, speech.duration)
    assert [t.word for t in timings] == words
    assert heard_share(timings) >= MIN_HEARD_SHARE
    assert not [t for t in timings if t.source == "guess"]
