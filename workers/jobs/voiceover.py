"""Making a video's voiceover: a clip per scene, every word timed (voice/, docs/pipeline.md §4–5).

Runs once the script is approved. A clip is keyed by hash(narration + voice + speed): a scene
whose clip already has its key is kept, audio made earlier under the key is reused, and only the
rest is spoken. So "Regenerate changed" is this same job again. Scenes that need a visual plan
get one next.
"""

import asyncio
import logging
import uuid

from sqlalchemy import select

from api.db.models import Clip, JobKind, Scene, Video
from api.jobs import latest_video_job
from api.render import plan_state
from api.schemas.jobs import LogEvent
from api.schemas.voiceover import VoiceSettings
from api.status import Status
from api.voiceover import (
    clip_key,
    is_busy,
    latest_clips,
    script_approved,
    video_scenes,
    voice_settings,
)
from voice.timestamps import (
    MIN_HEARD_SHARE,
    check_timings,
    heard_share,
    script_words,
    word_timings,
)
from voice.tts import wav_bytes
from workers.context import JobContext, Services

log = logging.getLogger(__name__)
GOOD = (Status.DONE, Status.NEEDS_YOU)  # clips with audio and timings


async def make_voiceover(ctx: JobContext) -> None:
    video = await ctx.session.get(Video, ctx.job.video_id)
    if video is None:
        raise LookupError(f"Video {ctx.job.video_id} not found")
    scenes = await video_scenes(ctx.session, video.id)
    if not script_approved(scenes):
        raise ValueError("Approve the script before making the voiceover")
    settings = voice_settings(video)
    current = await latest_clips(ctx.session, scenes)

    failed = 0
    try:
        for number, scene in enumerate(scenes, start=1):
            clip = current.get(scene.id)
            if clip and clip.cache_key == clip_key(scene, settings) and clip.status in GOOD:
                await ctx.send(_log(number, scene, "Unchanged, kept", clip.status))
            else:
                clip, detail = await _new_clip(ctx, scene, settings)
                if clip.status == Status.FAILED:
                    failed += 1
                await ctx.send(_log(number, scene, detail, clip.status))
            await ctx.checkpoint(f"scene_{number}", number / len(scenes))
    finally:
        # Free the models' memory for whatever runs next (one local model at a time).
        ctx.services.voices[settings.provider].unload()
        ctx.services.transcriber.unload()
    await _plan_next(ctx, video.id, scenes)
    if failed:
        raise RuntimeError(f"{failed} of {len(scenes)} clips failed; see the scenes marked failed")


async def _new_clip(ctx: JobContext, scene: Scene, settings: VoiceSettings) -> tuple[Clip, str]:
    """Reuse audio made earlier under the same key, or speak the scene. Returns the clip (saved
    by the next checkpoint) and a line for the job log."""
    key = clip_key(scene, settings)
    clip = Clip(
        scene_id=scene.id,
        provider=settings.provider,
        voice=settings.voice,
        speed=settings.speed,
        narration_hash=scene.narration_hash,
        cache_key=key,
    )
    earlier = await ctx.session.scalar(
        select(Clip)
        .where(Clip.cache_key == key, Clip.status.in_(GOOD))
        .order_by(Clip.created_at.desc())
        .limit(1)
    )
    ctx.session.add(clip)
    if earlier:
        clip.object_key = earlier.object_key
        clip.duration = earlier.duration
        clip.word_timings = earlier.word_timings
        clip.status, clip.error = earlier.status, earlier.error
        return clip, f"Same narration and voice as before: {clip.duration:.1f} s reused"
    try:
        return clip, await _speak(ctx.services, scene.narration, settings, clip)
    except Exception as error:  # one scene failing shouldn't stop the others
        log.exception("Scene %s failed", scene.id)
        clip.status, clip.error = Status.FAILED, str(error) or type(error).__name__
        return clip, clip.error


async def _speak(services: Services, narration: str, settings: VoiceSettings, clip: Clip) -> str:
    """Speak the narration, time its words with Whisper, check them, and store the audio."""
    engine = services.voices.get(settings.provider)
    if engine is None:
        raise ValueError(f"The {settings.provider} voice isn't set up yet")
    speech = await asyncio.to_thread(engine.speak, narration, settings.voice, settings.speed)
    wav = wav_bytes(speech)
    heard = await asyncio.to_thread(services.transcriber.words, wav)
    timings = word_timings(script_words(narration), heard, speech.words, speech.duration)
    check_timings(timings, speech.duration)

    clip.object_key = f"clips/{clip.cache_key}.wav"
    await services.media.put(clip.object_key, wav, "audio/wav")
    clip.duration = round(speech.duration, 3)
    clip.word_timings = [timing.model_dump() for timing in timings]
    share = heard_share(timings)
    heard_words = sum(timing.source == "heard" for timing in timings)
    detail = f"{clip.duration:.1f} s, Whisper heard {heard_words} of {len(timings)} words"
    if share >= MIN_HEARD_SHARE:
        clip.status, clip.error = Status.DONE, None
        return detail
    clip.status = Status.NEEDS_YOU
    clip.error = f"Whisper heard only {share:.0%} of the words: listen to this clip"
    return f"{detail}. {clip.error}"


async def _plan_next(ctx: JobContext, video_id: uuid.UUID, scenes: list[Scene]) -> None:
    """Plan the visuals of scenes that have no plan or an old one, after the voice (one local
    model at a time: the worker runs jobs one by one)."""
    if all(plan_state(scene) == "ready" for scene in scenes):
        return
    if not is_busy(await latest_video_job(ctx.session, video_id, JobKind.PLAN_VISUALS)):
        await ctx.start_next(JobKind.PLAN_VISUALS)


def _log(number: int, scene: Scene, detail: str, status: Status) -> LogEvent:
    return LogEvent(title=f"Scene {number} · {scene.title}", detail=detail, status=status)
