# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["faster-whisper>=1.1", "numpy", "pydantic>=2.9"]
# ///
"""Spike step 3: Whisper word timestamps aligned back onto the script, compared with Kokoro's.

uv run spikes/media/s3_align.py [--model small.en] [--prompt]
"""

from __future__ import annotations

import argparse
import statistics
import subprocess
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from common import AUDIO, OUT, Script, WordTiming, align, read_json, script_words, write_json


def load_16k(path: Path) -> np.ndarray:
    """Decode with ffmpeg; faster-whisper's own decoder breaks on current PyAV releases."""
    raw = subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-i",
            str(path),
            "-f",
            "f32le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-",
        ],
        check=True,
        capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="small.en")
    parser.add_argument("--prompt", action="store_true", help="bias Whisper with the script text")
    args = parser.parse_args()

    script = Script.model_validate(read_json(OUT / "script.json"))
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    kokoro_path = OUT / "timings_kokoro.json"
    kokoro = {
        (t["scene_id"], t["index"]): WordTiming.model_validate(t)
        for t in (read_json(kokoro_path) if kokoro_path.exists() else [])
    }

    timings, report = [], []
    for scene in script.scenes:
        started = time.perf_counter()
        segments, _ = model.transcribe(
            load_16k(AUDIO / f"{scene.id}.wav"),
            language="en",
            word_timestamps=True,
            initial_prompt=scene.narration if args.prompt else None,
        )
        heard = [(w.word.strip(), w.start, w.end) for s in segments for w in s.words or []]
        seconds = time.perf_counter() - started

        words = script_words(scene.narration)
        aligned = align(scene.id, words, heard)
        timings += [t.model_dump() for t in aligned]

        diffs = [
            abs(t.start - kokoro[(scene.id, t.index)].start)
            for t in aligned
            if (scene.id, t.index) in kokoro and t.matched and kokoro[(scene.id, t.index)].matched
        ]
        report.append(
            {
                "scene": scene.id,
                "transcribe_seconds": round(seconds, 2),
                "script_words": len(words),
                "heard_words": len(heard),
                "matched_words": sum(t.matched for t in aligned),
                "vs_kokoro_median_ms": round(statistics.median(diffs) * 1000) if diffs else None,
                "vs_kokoro_max_ms": round(max(diffs) * 1000) if diffs else None,
            }
        )
        print(report[-1])

    write_json(OUT / "timings_whisper.json", timings)
    write_json(OUT / "s3_report.json", report)


if __name__ == "__main__":
    main()
