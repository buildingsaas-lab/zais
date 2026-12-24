# Media spike — findings

Run on 2026-12-24, on an M1 Pro with 16 GB RAM. Topic: "Why is the sky blue?", 4 scenes, 3 sources.
Output: a 59 s 1080p30 MP4 with voiceover, word-highlighted captions and two SFX cued to words.

**Verdict: the chain works locally, end to end, in about 2 minutes for a 1-minute video.**
Two design changes come out of it: the LLM in `CLAUDE.md` does not fit this machine, and narration
needs a "spoken form" rule. Details and numbers below.

## Results by question

| # | Question | Result |
| - | --- | --- |
| 1 | Can a local Qwen write a sourced script into our schema? | **Yes, with qwen3:8b**: 5/5 valid after retries, 3/5 first try |
| 2 | Does Kokoro give word timings natively? | **Yes**: 144/144 script words timed, at 0.12× real time on CPU |
| 3 | Is the Whisper fallback accurate enough? | **Yes**: median 40–55 ms from Kokoro's timings, worst 393 ms |
| 4 | Does HyperFrames render captions + word-anchored SFX in sync? | **Yes**: check passes, 0 ms audio drift, SFX present at cue times |

## 1. Script (structured output)

| Model, prompt | First try valid | Valid after ≤ 2 retries | Time per clean run |
| --- | --- | --- | --- |
| qwen3:1.7b, prompt v1 | 0/3 | 0/3 | ~30 s (81 tok/s) |
| qwen3:8b, prompt v1 | 0/5 | 1/5 | — |
| qwen3:8b, prompt v2 | 3/5 | 5/5 | 24–33 s (22 tok/s) |
| qwen3:8b, prompt v2, thinking on | 2/3 | 3/3 | 49–55 s |

- **The Qwen4-35B-A3B in `CLAUDE.md` does not fit here.** Its smallest Ollama build is about
  36 GB; this machine has 16 GB. qwen3:8b (5.2 GB) is the largest Qwen that leaves room for TTS.
- Ollama's `format=<json schema>` made **every** response parse (0 schema failures in 36 attempts over 16 runs).
  Retries are only needed for content rules (word counts, headline length, source ids).
- Prompt v1 failed because the limits lived only in the schema's field descriptions, and because my
  check demanded claims in every scene. v2 states the limits in the prompt and allows a claim-less
  wrap-up scene. **Rule: put every limit in the prompt text, not only in `Field(description=...)`.**
- Retry feedback works on 8B (it fixes the named problem) and does nothing on 1.7B (same errors 3×).
- Thinking mode costs ~1.7× time with no gain on this task. Keep it off for the script writer unless
  evals say otherwise.
- **Quality problems the validator can't see:**
  - The model copies source text verbatim, including "1/wavelength^4" and "(blue, violet)".
  - Scene 4 said "shorter wavelengths like blue are scattered in all directions" with `claims: []`,
    an unsourced factual statement. The script check must read narration, not just the claims list.

## 2. Voiceover (Kokoro-82M, voice `af_heart`, CPU)

| Scene | Audio | Synthesis | Real-time factor | Words timed natively |
| --- | --- | --- | --- | --- |
| 1 | 22.8 s | 2.8 s | 0.12 | 50/50 |
| 2 | 12.6 s | 1.4 s | 0.11 | 35/35 |
| 3 | 11.0 s | 1.3 s | 0.12 | 29/29 |
| 4 | 10.8 s | 1.2 s | 0.11 | 30/30 |

- Native token timings (`result.tokens[i].start_ts/end_ts`) cover every word, punctuation included.
  **Kokoro's timings should be the primary source**, not a nice-to-have.
- Kokoro reads symbols literally: "1/wavelength^4" came out as "one slash wavelength four".
- Setup traps (pin these when `voice/` is built):
  - `torch<2.10`: torch 2.16 removed `torch.jit.script`, which `spacy-curated-transformers`
    (pulled in by `misaki[en]`) still calls at import.
  - `misaki` downloads its spaCy model with pip at first run, and uv environments have no pip.
    Add the `en_core_web_sm` wheel as a dependency instead of relying on that.
  - espeak-ng (Homebrew) for out-of-vocabulary words.

## 3. Word timings fallback (faster-whisper `small.en`, int8, CPU)

| Scene | Transcribe | Script words matched | vs Kokoro, median | vs Kokoro, max |
| --- | --- | --- | --- | --- |
| 1 | 2.6 s | 48/50 | 55 ms | 393 ms |
| 2 | 1.5 s | 35/35 | 40 ms | 325 ms |
| 3 | 1.3 s | 29/29 | 55 ms | 250 ms |
| 4 | 1.4 s | 30/30 | 55 ms | 300 ms |

- The two unmatched words were "colours." (Whisper wrote "colors") and "1/wavelength^4." (heard as
  "one slash wavelength four"). The aligner kept the script's spelling and interpolated their times,
  which is the behaviour we want for captions.
- A ~50 ms median is under 2 frames at 30 fps: fine for captions and SFX cues.
- faster-whisper's own audio decoder breaks on current PyAV (`metadata_errors` argument removed), and
  old PyAV has no wheel for Python 3.12 on arm64. Decoding with ffmpeg to a 16 kHz array avoids PyAV.
- HyperFrames ships `npx hyperframes transcribe` (whisper) too. It could replace faster-whisper for
  the fallback and save a Python dependency; not tested here.

## 4. Compose + render (HyperFrames 0.10.67)

| Step | Time |
| --- | --- |
| `check --json` | 3.4 s (8.4 s on first run) |
| `render --quality draft`, 59.3 s video | 24.0 s |
| `render --quality looks`, 59.3 s video | 25.6 s |

- Output: H.264 1920×1080 30 fps + AAC, duration exactly the root's `data-duration`.
- Audio sync: voice offset in the render is 0 ms at 5 s, 30 s and 55 s.
- SFX: the whoosh adds −28 dB where the voice is quiet, and the pop adds −23 dB at its cue.
- Captions: frames at word start times show that word highlighted (checked at 11.1 s, 23.7 s, 42.8 s).
- **Compose rules the checker taught us** (each was a warning on the first render):
  - Every cued `<audio>` needs `data-duration` (from ffprobe). Without it the clip stays live until
    the video ends, and cues overlap.
  - Clamp each caption group's end to the next group's start: one group on screen at a time.
  - Frame 0 must show something (it is the thumbnail on social players): the first scene starts at 0 s
    even when the voice starts later.
- 41 caption groups in one file draws a "too dense" warning. Acceptable: Studio wants every caption on
  one captions track.
- The generated page loads GSAP from a CDN, so render workers need network or a vendored copy.

## Changes to make in the design

1. **`CLAUDE.md` stack, LLM:** default local model `qwen3:8b`. Keep Qwen4-35B-A3B as an option per
   node for a machine with ≥ 48 GB or a cloud model.
2. **`docs/pipeline.md` §3 Script:** limits stated in the prompt; a scene may have no claims; add a
   *spoken form* rule (no symbols, formulas, brackets or bare numbers that read badly) and a check that
   rejects `/ ^ ( ) [ ] =` in narration.
3. **`docs/pipeline.md` §3 Script:** a claim-coverage check that reads narration sentences, not just
   claims. (Fact check runs on the research pack, before the script exists.)
4. **`docs/pipeline.md` §5 Word timings:** Kokoro native timings are primary and complete; Whisper
   alignment only for `QwenCloneTTS` or when Kokoro returns no timings. Decode audio with ffmpeg.
5. **`docs/pipeline.md` §7 Compose:** the three compose rules above; vendor GSAP.
6. **`ROADMAP.md` M7:** pin `torch<2.10`; ship the spaCy model wheel; espeak-ng in setup docs.
7. **Throughput budget (1-minute video, this machine):** script 25–90 s, voice 7 s, timings 7 s,
   render 25 s. A 10-minute video should be about 10× that, which still fits one worker.

## Not tested

QwenCloneTTS, the vision critic, library search, Remotion, videos longer than a minute, memory with
the LLM, TTS and render loaded at once (we ran them one after another, unloading the LLM first).
