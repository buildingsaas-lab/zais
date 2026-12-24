# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["kokoro>=0.9.4", "torch<2.10", "soundfile", "pydantic>=2.9", "pip"]
# ///
"""Spike step 2: Kokoro voiceover per scene, and does it give word timings natively?

`pip` is listed only because misaki downloads its spaCy model with pip at first run.

    uv run spikes/media/s2_tts.py [--voice af_heart] [--speed 1.0]
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import soundfile as sf
from kokoro import KPipeline

from common import AUDIO, OUT, Script, align, read_json, script_words, write_json

SAMPLE_RATE = 24_000


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", default="af_heart")
    parser.add_argument("--speed", type=float, default=1.0)
    args = parser.parse_args()

    script = Script.model_validate(read_json(OUT / "script.json"))
    pipeline = KPipeline(lang_code="a")  # American English
    AUDIO.mkdir(parents=True, exist_ok=True)

    timings, report = [], []
    for scene in script.scenes:
        started = time.perf_counter()
        chunks, heard, offset = [], [], 0.0
        for result in pipeline(scene.narration, voice=args.voice, speed=args.speed):
            audio = result.audio.numpy()
            chunks.append(audio)
            for token in result.tokens or []:
                if token.start_ts is not None and token.end_ts is not None:
                    heard.append((token.text, offset + token.start_ts, offset + token.end_ts))
            offset += len(audio) / SAMPLE_RATE
        wav = np.concatenate(chunks)
        sf.write(AUDIO / f"{scene.id}.wav", wav, SAMPLE_RATE)
        seconds = time.perf_counter() - started
        duration = len(wav) / SAMPLE_RATE

        words = script_words(scene.narration)
        heard = [h for h in heard if any(c.isalnum() for c in h[0])]  # drop punctuation tokens
        aligned = align(scene.id, words, heard) if heard else []
        timings += [t.model_dump() for t in aligned]
        report.append(
            {
                "scene": scene.id,
                "audio_seconds": round(duration, 2),
                "synth_seconds": round(seconds, 2),
                "realtime_factor": round(seconds / duration, 3),
                "script_words": len(words),
                "kokoro_timed_tokens": len(heard),
                "matched_words": sum(t.matched for t in aligned),
            }
        )
        print(report[-1])

    write_json(OUT / "timings_kokoro.json", timings)
    write_json(OUT / "s2_report.json", report)
    print(f"saved {len(timings)} word timings to {OUT / 'timings_kokoro.json'}")


if __name__ == "__main__":
    main()
