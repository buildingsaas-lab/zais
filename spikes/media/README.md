# Media spike

Throwaway code that tests the media chain on a local machine before M7 and M8 are built:
script (Ollama) → voiceover (Kokoro) → word timings (Kokoro native, Whisper fallback) → HyperFrames MP4.
Results are in [FINDINGS.md](FINDINGS.md). Nothing here is imported by the app.

Each script declares its own dependencies (PEP 723), so `uv run` builds a separate environment and
the project's `pyproject.toml` is untouched. Output goes to `out/` (git-ignored).

Needs: Ollama with `qwen3:8b`, ffmpeg, espeak-ng, Node 22+.

```bash
uv run spikes/media/s1_script.py --model qwen3:8b --runs 5   # writes out/script.json
uv run spikes/media/s2_tts.py                                 # out/audio/*.wav, out/timings_kokoro.json
uv run spikes/media/s3_align.py                               # out/timings_whisper.json + comparison
uv run spikes/media/s4_compose.py --render                    # out/hf/ project, out/spike_kokoro.mp4
```
