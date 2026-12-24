# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["ollama>=0.5", "pydantic>=2.9"]
# ///
"""Spike step 1: can a local Qwen write a sourced script into our schema reliably?

Runs the same prompt N times. Each run gets up to 2 retries with the validation error fed back.
Prints first-try and final validity, time and tokens per second, then saves the first valid script.

    uv run spikes/media/s1_script.py --model qwen3:8b --runs 5 [--think]
"""

from __future__ import annotations

import argparse
import time

import ollama
from pydantic import ValidationError

from common import OUT, Script, write_json

SOURCES = {
    "s1": "Sunlight contains all visible colours. Air molecules scatter short wavelengths "
    "(blue, violet) much more than long ones (red): scattering strength goes as 1/wavelength^4. "
    "This is Rayleigh scattering, described by Lord Rayleigh in 1871.",
    "s2": "Violet light is scattered even more than blue, but the sky looks blue because the Sun "
    "emits less violet, some violet is absorbed high in the atmosphere, and human eyes are "
    "more sensitive to blue.",
    "s3": "At sunrise and sunset sunlight crosses far more atmosphere before reaching you. Most "
    "blue is scattered out of the direct beam on the way, leaving the reds and oranges.",
}

PROMPT = """You write narration for a short YouTube explainer.
Topic: Why is the sky blue?

Write exactly 4 scenes, with ids scene-1 to scene-4. Each scene's narration is 25 to 60 words,
spoken, plain English, no stage directions. Scene 1 opens with a hook question.
on_screen_text is a headline of at most 6 words.
Every factual statement must appear in that scene's claims with the id of the source that backs it.
A scene with no factual statement (for example a wrap-up) has an empty claims list.
Use only these sources, and only these ids:

{sources}

Return JSON that matches the schema."""


def check(script: Script) -> list[str]:
    """Rules the schema can't express. Mirrors what the real script node will enforce."""
    problems = []
    if len(script.scenes) != 4:
        problems.append(f"expected 4 scenes, got {len(script.scenes)}")
    for scene in script.scenes:
        n = len(scene.narration.split())
        if not 25 <= n <= 60:
            problems.append(f"{scene.id}: narration has {n} words, needs 25-60")
        if len(scene.on_screen_text.split()) > 6:
            problems.append(f"{scene.id}: on_screen_text is over 6 words")
        for claim in scene.claims:
            if claim.source_id not in SOURCES:
                problems.append(f"{scene.id}: unknown source_id {claim.source_id!r}")
    if sum(len(s.claims) for s in script.scenes) < 3:
        problems.append("fewer than 3 sourced claims in the whole script")
    return problems


def run_once(model: str, think: bool) -> dict:
    sources = "\n".join(f"[{sid}] {text}" for sid, text in SOURCES.items())
    messages = [{"role": "user", "content": PROMPT.format(sources=sources)}]
    started = time.perf_counter()
    tokens, gen_seconds = 0, 0.0
    errors: list[str] = []
    for attempt in range(1, 4):  # first try + max 2 retries
        response = ollama.chat(
            model=model,
            messages=messages,
            format=Script.model_json_schema(),
            think=think,
            options={"temperature": 0.7, "num_ctx": 8192},
        )
        tokens += response.eval_count or 0
        gen_seconds += (response.eval_duration or 0) / 1e9
        content = response.message.content
        try:
            script = Script.model_validate_json(content)
            problems = check(script)
        except ValidationError as exc:
            script, problems = None, [str(exc)[:400]]
        if not problems:
            return {
                "attempts": attempt,
                "valid": True,
                "seconds": round(time.perf_counter() - started, 1),
                "tokens_per_second": round(tokens / gen_seconds, 1) if gen_seconds else None,
                "errors": errors,
                "script": script.model_dump(),
            }
        errors.append("; ".join(problems))
        messages += [
            {"role": "assistant", "content": content},
            {
                "role": "user",
                "content": "Fix these problems and return the whole JSON again: "
                + "; ".join(problems),
            },
        ]
    return {
        "attempts": 3,
        "valid": False,
        "seconds": round(time.perf_counter() - started, 1),
        "tokens_per_second": round(tokens / gen_seconds, 1) if gen_seconds else None,
        "errors": errors,
        "script": None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3:8b")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--think", action="store_true")
    args = parser.parse_args()

    results = []
    for i in range(args.runs):
        result = run_once(args.model, args.think)
        results.append(result)
        print(
            f"run {i + 1}: valid={result['valid']} attempts={result['attempts']} "
            f"{result['seconds']}s {result['tokens_per_second']} tok/s"
        )
        for err in result["errors"]:
            print(f"    retry because: {err[:200]}")

    ollama.generate(model=args.model, prompt="", keep_alive=0)  # unload before TTS

    first_try = sum(r["valid"] and r["attempts"] == 1 for r in results)
    final = sum(r["valid"] for r in results)
    print(f"\nfirst-try valid: {first_try}/{args.runs}   valid after retries: {final}/{args.runs}")
    tag = f"{args.model.replace(':', '_')}{'_think' if args.think else ''}"
    write_json(OUT / f"s1_results_{tag}.json", results)
    best = next((r["script"] for r in results if r["valid"]), None)
    if best:
        write_json(OUT / "script.json", best)
        print(f"saved {OUT / 'script.json'}")


if __name__ == "__main__":
    main()
