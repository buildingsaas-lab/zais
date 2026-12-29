/**
 * Mock data for the UI shell (M2). Shapes extend the generated API types, so swapping a mock
 * for a real `api.GET(...)` later only changes where the data comes from.
 */
import type { DecisionSignal, Status, TopicDetail, TopicFormat, VideoSummary } from "@/lib/api";

export const STAGES = [
  { key: "script", label: "Script", tab: "Script" },
  { key: "voice", label: "Voice", tab: "Voiceover" },
  { key: "render", label: "Render", tab: "Render" },
  { key: "repurpose", label: "Repurpose", tab: "Repurpose" },
] as const;

export type Stage = (typeof STAGES)[number]["key"];

/** Sample videos are long videos with no shorts. */
export type MockVideo = Omit<
  VideoSummary,
  "plan" | "script_status" | "voice_status" | "render_status" | "format" | "shorts"
> & {
  stages: Record<Stage, Status>;
  /** Runtime of the finished video, e.g. "18 min". */
  runtime?: string;
};

export type ResearchSummary = { facts: number; sources: number; flagged: number };

/** A source in the topic's research pack. */
export type MockSource = { id: string; title: string };

/** A factual claim in a scene, backed by one source. Flagged claims are never stated as fact. */
export type MockClaim = {
  text: string;
  sourceId: string;
  confidence: "high" | "low";
  flagged: boolean;
};

export const VISUALS = [
  { key: "title_card", label: "Title card", short: "Title card" },
  { key: "code", label: "Code walkthrough", short: "Code" },
  { key: "diagram", label: "Diagram", short: "Diagram" },
  { key: "chart", label: "Chart", short: "Chart" },
  { key: "screen", label: "Screen recording", short: "Screen" },
] as const;

export type Visual = (typeof VISUALS)[number]["key"];

export type MockScene = {
  id: string;
  position: number;
  title: string;
  visual: Visual;
  /** Planned length in seconds. */
  duration: number;
  narration: string;
  /** Word the visual highlights when it is spoken. */
  highlightWord: string;
  claims: MockClaim[];
};

export type MockTopic = Omit<
  TopicDetail,
  | "videos"
  | "analysis_job_id"
  | "decision"
  | "format"
  | "target_minutes"
  | "research"
  | "fact_check_note"
  | "video_count"
  | "shorts_only"
> & {
  format: TopicFormat;
  /** Shown as-is until the API supplies it; avoids clock reads during prerender. */
  updatedLabel: string;
  videos: MockVideo[];
  research: ResearchSummary;
  sources: MockSource[];
  signals: DecisionSignal[];
};

const NOT_STARTED: Record<Stage, Status> = {
  script: "not_started",
  voice: "not_started",
  render: "not_started",
  repurpose: "not_started",
};

const ALL_DONE: Record<Stage, Status> = {
  script: "done",
  voice: "done",
  render: "done",
  repurpose: "done",
};

const timestamps = {
  created_at: "2026-12-20T09:00:00Z",
  updated_at: "2026-12-24T09:00:00Z",
};

export const topics: MockTopic[] = [
  {
    id: "8f0e3a52-6a4e-4c41-9d0b-1f6f3c2a7b01",
    title: "LangGraph human-in-the-loop",
    brief: "How interrupt() and Command(resume) let a human approve agent work.",
    status: "needs_you",
    format: "series",
    audience: "Intermediate devs",
    updatedLabel: "Updated just now",
    ...timestamps,
    videos: [
      {
        id: "1c9b7e44-2f0a-4d6e-8a51-0b6d9e3f4a11",
        episode: 1,
        title: "Why agents need a human checkpoint",
        status: "done",
        runtime: "18 min",
        stages: ALL_DONE,
      },
      {
        id: "2d8a6f33-3e1b-4c7f-9b62-1c7e0f4a5b22",
        episode: 2,
        title: "interrupt() and Command(resume) in practice",
        status: "needs_you",
        stages: { ...NOT_STARTED, script: "needs_you" },
      },
      {
        id: "3e7b5a22-4f2c-4b80-8c73-2d8f1a5b6c33",
        episode: 3,
        title: "Approvals that survive a server restart",
        status: "not_started",
        stages: NOT_STARTED,
      },
    ],
    research: { facts: 24, sources: 11, flagged: 1 },
    sources: [
      { id: "src-lg-docs-hitl", title: "LangGraph docs: human-in-the-loop" },
      { id: "src-lg-docs-persist", title: "LangGraph docs: persistence" },
      { id: "src-blog-2025", title: "Blog post, 2025" },
    ],
    signals: [
      { name: "Topic breadth", value: "Wide", score: 0.78 },
      { name: "Prerequisites", value: "3 concepts", score: 0.6 },
      { name: "Estimated runtime", value: "~70 min", score: 0.85 },
      { name: "Distinct outcomes", value: "3", score: 0.66 },
    ],
  },
  {
    id: "9a1f4b63-7b5f-4d52-8e1c-2a7a4d3b8c02",
    title: "Kokoro vs voice cloning",
    brief: "When a stock local voice beats a cloned one, and what each costs.",
    status: "running",
    format: "single",
    audience: "Creators",
    updatedLabel: "Updated 12 min ago",
    ...timestamps,
    videos: [
      {
        id: "4f6c4b11-5a3d-4c91-9d84-3e9a2b6c7d44",
        episode: 1,
        title: "Kokoro vs voice cloning for creators",
        status: "running",
        stages: { script: "done", voice: "done", render: "running", repurpose: "not_started" },
      },
    ],
    research: { facts: 12, sources: 7, flagged: 0 },
    sources: [
      { id: "src-kokoro-card", title: "Kokoro-82M model card" },
      { id: "src-qwen-tts", title: "Qwen TTS docs" },
    ],
    signals: [
      { name: "Topic breadth", value: "Narrow", score: 0.3 },
      { name: "Prerequisites", value: "1 concept", score: 0.2 },
      { name: "Estimated runtime", value: "~14 min", score: 0.25 },
      { name: "Distinct outcomes", value: "1", score: 0.2 },
    ],
  },
  {
    id: "b2a05c74-8c60-4e63-9f2d-3b8b5e4c9d03",
    title: "HyperFrames vs Remotion",
    brief: "Two ways to render video from code, compared for agent-driven pipelines.",
    status: "needs_you",
    format: "single",
    audience: "Intermediate devs",
    updatedLabel: "Updated 1 h ago",
    ...timestamps,
    videos: [
      {
        id: "5a5d3c00-6b4e-4da2-8e95-4f0b3c7d8e55",
        episode: 1,
        title: "HyperFrames vs Remotion for agents",
        status: "needs_you",
        stages: { ...NOT_STARTED, script: "needs_you" },
      },
    ],
    research: { facts: 15, sources: 9, flagged: 2 },
    sources: [
      { id: "src-hf-docs", title: "HyperFrames docs" },
      { id: "src-remotion-docs", title: "Remotion docs" },
      { id: "src-forum-2026", title: "Forum thread, 2026" },
    ],
    signals: [
      { name: "Topic breadth", value: "Medium", score: 0.45 },
      { name: "Prerequisites", value: "2 concepts", score: 0.4 },
      { name: "Estimated runtime", value: "~20 min", score: 0.35 },
      { name: "Distinct outcomes", value: "1", score: 0.2 },
    ],
  },
  {
    id: "c3b16d85-9d71-4f74-8a3e-4c9c6f5d0e04",
    title: "Pydantic Evals",
    brief: "What evals are and how to write your first one.",
    status: "needs_you",
    format: "single",
    audience: "Beginners",
    updatedLabel: "Yesterday",
    ...timestamps,
    videos: [
      {
        id: "6b4e2d99-7c5f-4eb3-9fa6-5a1c4d8e9f66",
        episode: 1,
        title: "What are evals",
        status: "needs_you",
        stages: { script: "done", voice: "needs_you", render: "not_started", repurpose: "not_started" },
      },
    ],
    research: { facts: 10, sources: 6, flagged: 0 },
    sources: [{ id: "src-pyd-evals", title: "Pydantic Evals docs" }],
    signals: [
      { name: "Topic breadth", value: "Narrow", score: 0.25 },
      { name: "Prerequisites", value: "1 concept", score: 0.2 },
      { name: "Estimated runtime", value: "~12 min", score: 0.2 },
      { name: "Distinct outcomes", value: "1", score: 0.2 },
    ],
  },
];

const claim = (text: string, sourceId: string, flagged = false): MockClaim => ({
  text,
  sourceId,
  confidence: flagged ? "low" : "high",
  flagged,
});

/** Scripts by video id. Videos whose script isn't written yet have none. */
export const scripts: Record<string, MockScene[]> = {
  "1c9b7e44-2f0a-4d6e-8a51-0b6d9e3f4a11": [
    {
      id: "s-ep1-1",
      position: 1,
      title: "Hook",
      visual: "title_card",
      duration: 25,
      narration: "My agent wrote a whole video script, and I never read it before it went out.",
      highlightWord: "never",
      claims: [],
    },
    {
      id: "s-ep1-2",
      position: 2,
      title: "Where agents go wrong",
      visual: "diagram",
      duration: 240,
      narration:
        "An agent that acts on its own output has no point where a person can say stop. A human checkpoint is that point.",
      highlightWord: "checkpoint",
      claims: [
        claim("LangGraph can pause a graph for human input.", "src-lg-docs-hitl"),
      ],
    },
    {
      id: "s-ep1-3",
      position: 3,
      title: "What a checkpoint looks like",
      visual: "screen",
      duration: 300,
      narration:
        "In my studio, every script stops at a review screen. Nothing gets a voice or a render until I press approve.",
      highlightWord: "approve",
      claims: [],
    },
    {
      id: "s-ep1-4",
      position: 4,
      title: "Recap + next episode",
      visual: "title_card",
      duration: 60,
      narration: "Next time, the code that makes the agent stop and wait.",
      highlightWord: "wait",
      claims: [],
    },
  ],
  "2d8a6f33-3e1b-4c7f-9b62-1c7e0f4a5b22": [
    {
      id: "s-ep2-1",
      position: 1,
      title: "Hook",
      visual: "title_card",
      duration: 20,
      narration:
        "Last week my agent almost published a script I never read. So I made it stop and wait for me.",
      highlightWord: "wait",
      claims: [],
    },
    {
      id: "s-ep2-2",
      position: 2,
      title: "What interrupt() does",
      visual: "code",
      duration: 130,
      narration:
        "Here is the whole trick. Inside my script review node I call interrupt and pass it the draft. The graph saves its state to Postgres and stops. When I click approve in the UI, I send a resume command with my edits, and the same thread picks up exactly where it left off.",
      highlightWord: "interrupt",
      claims: [
        claim("interrupt() pauses the graph and surfaces a value to the client.", "src-lg-docs-hitl"),
        claim("Resuming needs a checkpointer and the same thread_id.", "src-lg-docs-persist"),
        claim("State is always saved to Postgres automatically.", "src-blog-2025", true),
      ],
    },
    {
      id: "s-ep2-3",
      position: 3,
      title: "Checkpointer setup",
      visual: "code",
      duration: 220,
      narration: "None of this works without a checkpointer, so let me wire one up.",
      highlightWord: "checkpointer",
      claims: [
        claim("Resuming needs a checkpointer and the same thread_id.", "src-lg-docs-persist"),
      ],
    },
    {
      id: "s-ep2-4",
      position: 4,
      title: "Resume after restart",
      visual: "screen",
      duration: 240,
      narration: "Now I kill the server in the middle of a review and bring it back.",
      highlightWord: "restart",
      claims: [],
    },
    {
      id: "s-ep2-5",
      position: 5,
      title: "Wiring the UI",
      visual: "screen",
      duration: 510,
      narration: "The approve button is one request to my FastAPI resume endpoint.",
      highlightWord: "approve",
      claims: [],
    },
    {
      id: "s-ep2-6",
      position: 6,
      title: "Recap + next episode",
      visual: "title_card",
      duration: 70,
      narration: "In the next episode the approval survives a full deploy.",
      highlightWord: "next",
      claims: [],
    },
  ],
  "4f6c4b11-5a3d-4c91-9d84-3e9a2b6c7d44": [
    {
      id: "s-kok-1",
      position: 1,
      title: "Hook",
      visual: "title_card",
      duration: 20,
      narration: "Can a free voice that runs on a laptop beat a clone of my own?",
      highlightWord: "free",
      claims: [],
    },
    {
      id: "s-kok-2",
      position: 2,
      title: "Kokoro on a CPU",
      visual: "chart",
      duration: 180,
      narration: "Kokoro runs on the CPU, at about eight times faster than real time on my machine.",
      highlightWord: "CPU",
      claims: [claim("Kokoro-82M runs on CPU.", "src-kokoro-card")],
    },
    {
      id: "s-kok-3",
      position: 3,
      title: "When the clone wins",
      visual: "diagram",
      duration: 240,
      narration:
        "A clone of my voice sounds like me, but it is heavier, so I only use it for the final render.",
      highlightWord: "final",
      claims: [],
    },
  ],
  "5a5d3c00-6b4e-4da2-8e95-4f0b3c7d8e55": [
    {
      id: "s-hf-1",
      position: 1,
      title: "Hook",
      visual: "title_card",
      duration: 20,
      narration: "Two tools turn code into video. Only one was built with agents in mind.",
      highlightWord: "agents",
      claims: [],
    },
    {
      id: "s-hf-2",
      position: 2,
      title: "HTML in, MP4 out",
      visual: "code",
      duration: 200,
      narration: "HyperFrames renders plain HTML. Remotion renders React components.",
      highlightWord: "HTML",
      claims: [
        claim("HyperFrames renders HTML compositions to video.", "src-hf-docs"),
        claim("Remotion renders React components to video.", "src-remotion-docs"),
        claim("HyperFrames renders twice as fast as Remotion.", "src-forum-2026", true),
      ],
    },
  ],
  "6b4e2d99-7c5f-4eb3-9fa6-5a1c4d8e9f66": [
    {
      id: "s-pe-1",
      position: 1,
      title: "What an eval is",
      visual: "diagram",
      duration: 300,
      narration: "An eval is a test for a model's output: a dataset, a task and a score.",
      highlightWord: "score",
      claims: [claim("Pydantic Evals runs a task over a dataset and scores it.", "src-pyd-evals")],
    },
    {
      id: "s-pe-2",
      position: 2,
      title: "Your first eval",
      visual: "code",
      duration: 360,
      narration: "Start with five examples you already know the answer to, and one score that says pass or fail.",
      highlightWord: "five",
      claims: [],
    },
  ],
};

export function getTopic(topicId: string): MockTopic | undefined {
  return topics.find((topic) => topic.id === topicId);
}

export function getVideo(
  topicId: string,
  videoId: string
): { topic: MockTopic; video: MockVideo } | undefined {
  const topic = getTopic(topicId);
  const video = topic?.videos.find((candidate) => candidate.id === videoId);
  return topic && video ? { topic, video } : undefined;
}

/** Every (topicId, videoId) pair, for generateStaticParams on video pages. */
export function videoParams(): { topicId: string; videoId: string }[] {
  return topics.flatMap((topic) =>
    topic.videos.map((video) => ({ topicId: topic.id, videoId: video.id }))
  );
}
