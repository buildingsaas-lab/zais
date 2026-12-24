/**
 * Mock voiceover clips, renders and repurposed assets for the M2 screens, keyed by video id.
 * A video with no entry here hasn't reached that stage yet.
 */
import type { Status } from "@/lib/api";
import { countWords, readingSeconds } from "@/lib/format";
import { type MockScene, scripts } from "@/lib/mock";

// ── Voiceover ────────────────────────────────────────────────────────────────

/** One word of a clip, in seconds from the start of the clip. */
export type WordTiming = { index: number; word: string; start: number; end: number };

export type MockClip = {
  sceneId: string;
  status: Status;
  /** The scene's narration changed after this clip was made: only this clip needs redoing. */
  stale: boolean;
  /** Seconds. */
  duration: number;
  words: WordTiming[];
};

/** Even word timings across the clip; Kokoro's real per-word timings replace these in M7. */
function evenTimings(narration: string, duration: number): WordTiming[] {
  const words = narration.trim().split(/\s+/);
  const step = duration / words.length;
  return words.map((word, index) => ({
    index,
    word,
    start: Math.round(index * step * 10) / 10,
    end: Math.round((index + 1) * step * 10) / 10,
  }));
}

function readyClip(scene: MockScene, stale = false): MockClip {
  const duration = readingSeconds(countWords(scene.narration));
  return {
    sceneId: scene.id,
    status: "done",
    stale,
    duration,
    words: evenTimings(scene.narration, duration),
  };
}

const EP1 = "1c9b7e44-2f0a-4d6e-8a51-0b6d9e3f4a11";
const KOKORO = "4f6c4b11-5a3d-4c91-9d84-3e9a2b6c7d44";
const EVALS = "6b4e2d99-7c5f-4eb3-9fa6-5a1c4d8e9f66";

export const clips: Record<string, MockClip[]> = {
  [EP1]: scripts[EP1].map((scene) => readyClip(scene)),
  [KOKORO]: scripts[KOKORO].map((scene) => readyClip(scene)),
  // Scene 2 was edited after its clip was made.
  [EVALS]: scripts[EVALS].map((scene) => readyClip(scene, scene.position === 2)),
};

export type VoiceSettings = { provider: "kokoro" | "qwen_clone"; speed: number; sceneGapMs: number };

export const VOICES = [
  {
    provider: "kokoro",
    name: "Kokoro · af_heart",
    tag: "Draft + default",
    description: "82M params, runs on CPU, word timestamps built in.",
  },
  {
    provider: "qwen_clone",
    name: "My voice · Qwen clone",
    tag: "Final render",
    description: "Sounds like me. Heavier, so it runs only on the final pass.",
  },
] as const;

// ── Render ───────────────────────────────────────────────────────────────────

export type CriticEntry = { status: Status; title: string; detail: string };

export type MockRender = {
  status: Status;
  /** Which try of the critic loop this is; the loop stops at `maxAttempts`. */
  attempt: number;
  maxAttempts: number;
  /** Scene the critic is working on, when it is working on one. */
  scenePosition: number | null;
  log: CriticEntry[];
};

export const renders: Record<string, MockRender> = {
  [EP1]: {
    status: "done",
    attempt: 1,
    maxAttempts: 3,
    scenePosition: null,
    log: [
      { status: "done", title: "Voice synced", detail: "All word timestamps from Kokoro, 0 gaps." },
      { status: "done", title: "Try 1 passed", detail: "Sampled 24 frames; text readable, nothing cut off." },
    ],
  },
  [KOKORO]: {
    status: "running",
    attempt: 2,
    maxAttempts: 3,
    scenePosition: 2,
    log: [
      { status: "done", title: "Voice synced", detail: "All word timestamps from Kokoro, 0 gaps." },
      {
        status: "needs_you",
        title: "Try 1 failed: chart labels too small",
        detail: "Frame 0:14, axis labels read at 14px on a 1080p frame. Raised to 18px.",
      },
      {
        status: "running",
        title: "Try 2 rendering",
        detail: "Composition hash changed, cached scenes 01 and 03 reused.",
      },
    ],
  },
};

export const RENDER_ENGINES = ["HyperFrames", "Remotion"] as const;
export const RESOLUTIONS = ["1920 × 1080", "3840 × 2160"] as const;
export const FRAME_RATES = ["30 fps", "60 fps"] as const;

// ── Repurpose ────────────────────────────────────────────────────────────────

export type MockShort = { caption: string; title: string; start: number; end: number; why: string };

/** A size check: `current / max unit`, with optional words before and after. */
export type LimitCheck = {
  current: number;
  max: number;
  unit?: string;
  before?: string;
  after?: string;
};

export type MockPost = { platform: string; name: string; body: string; check: LimitCheck };

export type MockRepurpose = { shorts: MockShort[]; posts: MockPost[] };

export const repurposed: Record<string, MockRepurpose> = {
  [EP1]: {
    shorts: [
      {
        caption: "My agent wrote a script I never read",
        title: "The hook",
        start: 0,
        end: 7,
        why: "Strongest opener, works with no context.",
      },
      {
        caption: "Nothing renders until I press approve",
        title: "The review screen",
        start: 12,
        end: 21,
        why: "Shows the checkpoint itself, nothing else needed to follow it.",
      },
    ],
    posts: [
      {
        platform: "x_thread",
        name: "X thread",
        body: "1/ My AI agent wrote a whole video script, and I never read it.\n\nSo I gave it a checkpoint. Here is why every agent needs one.",
        check: { before: "5 posts · max", current: 262, max: 280 },
      },
      {
        platform: "linkedin",
        name: "LinkedIn",
        body: "I am building an AI that makes my YouTube videos.\n\nThe most important feature is not the AI. It is the pause button.",
        check: { current: 1240, max: 3000, unit: "chars" },
      },
      {
        platform: "newsletter",
        name: "Newsletter",
        body: "Subject: The pause button my AI needed\n\nThis week I added a human checkpoint to Zais…",
        check: { current: 620, max: 1000, unit: "words" },
      },
      {
        platform: "blog",
        name: "Blog post",
        body: "Why agents need a human checkpoint, and where to put it",
        check: { current: 2900, max: 2000, unit: "words" },
      },
      {
        platform: "youtube_metadata",
        name: "YouTube metadata",
        body: "Why My AI Agent Has To Ask Me First\n\n00:00 Hook\n00:08 Where agents go wrong",
        check: { before: "Title", current: 35, max: 100, after: "4 chapters" },
      },
    ],
  },
};

export function fitsLimit(check: LimitCheck): boolean {
  return check.current <= check.max;
}

// ── Timeline ─────────────────────────────────────────────────────────────────

/** Silence between scenes in the voiceover. */
export const SCENE_GAP_SECONDS = 0.4;

export type TimelineScene = { scene: MockScene; clip: MockClip | null; start: number };

/** Each scene with its clip and where it starts in the finished video, in seconds. */
export function sceneTimeline(videoId: string): TimelineScene[] {
  const scenes = scripts[videoId] ?? [];
  const videoClips = clips[videoId] ?? [];
  let start = 0;
  return scenes.map((scene) => {
    const clip = videoClips.find((candidate) => candidate.sceneId === scene.id) ?? null;
    const entry = { scene, clip, start };
    start += (clip?.duration ?? 0) + SCENE_GAP_SECONDS;
    return entry;
  });
}
