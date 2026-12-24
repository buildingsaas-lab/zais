import io
import shutil
import wave

import numpy as np
import pytest

from voice.transcribe import WHISPER_SAMPLE_RATE, decode_16k
from voice.tts import Speech, clip_cache_key, wav_bytes


def one_second(sample_rate: int = 24_000) -> Speech:
    t = np.arange(sample_rate) / sample_rate
    return Speech((0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), sample_rate, [])


def test_wav_bytes_is_16_bit_mono_at_the_speech_rate() -> None:
    with wave.open(io.BytesIO(wav_bytes(one_second()))) as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 24_000)
        assert wav.getnframes() == 24_000


def test_the_cache_key_changes_with_narration_voice_and_speed() -> None:
    key = clip_cache_key("Hello there.", "kokoro", "af_heart", 1.0)

    assert key == clip_cache_key("Hello there.", "kokoro", "af_heart", 1)
    assert key != clip_cache_key("Hello there!", "kokoro", "af_heart", 1.0)
    assert key != clip_cache_key("Hello there.", "kokoro", "am_adam", 1.0)
    assert key != clip_cache_key("Hello there.", "kokoro", "af_heart", 1.1)
    assert key != clip_cache_key("Hello there.", "qwen_clone", "af_heart", 1.0)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_decode_16k_resamples_any_wav_for_whisper() -> None:
    samples = decode_16k(wav_bytes(one_second()))

    assert abs(len(samples) - WHISPER_SAMPLE_RATE) < 50
    assert samples.dtype == np.float32
