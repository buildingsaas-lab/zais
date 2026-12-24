/**
 * A mocked topic analysis for the Analyzing screen (M2). The events are shaped like the ones the
 * job's SSE stream will send in M3; the screen folds them into state with `applyEvent`.
 */
import type { Status } from "@/lib/api";
import type { TopicFormat } from "@/lib/mock";

export const ANALYSIS_STEPS = [
  { key: "analyze", title: "Topic analysis", description: "Scope, depth and prerequisites scored" },
  { key: "research", title: "Research", description: "Four workers searching in parallel" },
  {
    key: "fact_check",
    title: "Fact check",
    description: "Every fact checked against its source; weak ones go back to research",
  },
  {
    key: "plan",
    title: "Episode plan",
    description: "Outcomes and outline for each video, then it waits for your OK",
  },
] as const;

export type AnalysisStep = (typeof ANALYSIS_STEPS)[number]["key"];

export type ResearchWorker = { name: string; status: Status; progress: number; note: string };

export type AnalysisEvent =
  | { type: "step"; step: AnalysisStep; status: Status }
  | { type: "decision"; format: TopicFormat; videos: number; reason: string }
  | { type: "worker"; worker: ResearchWorker }
  | { type: "totals"; sources: number; facts: number; costUsd: number }
  | { type: "progress"; value: number };

/** One moment in the run: what happened (for the activity log) and the events it sent. */
export type TimelineEntry = { at: number; message: string; events: AnalysisEvent[] };

export type AnalysisState = {
  steps: Record<AnalysisStep, Status>;
  decision: { format: TopicFormat; videos: number; reason: string } | null;
  workers: ResearchWorker[];
  log: { at: number; message: string }[];
  sources: number;
  facts: number;
  costUsd: number;
  budgetUsd: number;
  progress: number;
};

export const initialAnalysisState: AnalysisState = {
  steps: { analyze: "running", research: "not_started", fact_check: "not_started", plan: "not_started" },
  decision: null,
  workers: [],
  log: [],
  sources: 0,
  facts: 0,
  costUsd: 0,
  budgetUsd: 1,
  progress: 0,
};

export function applyEvent(state: AnalysisState, event: AnalysisEvent): AnalysisState {
  switch (event.type) {
    case "step":
      return { ...state, steps: { ...state.steps, [event.step]: event.status } };
    case "decision":
      return { ...state, decision: { format: event.format, videos: event.videos, reason: event.reason } };
    case "worker": {
      // Replace the worker with the same name, or add it at the end.
      const isKnown = state.workers.some((worker) => worker.name === event.worker.name);
      const workers = isKnown
        ? state.workers.map((worker) => (worker.name === event.worker.name ? event.worker : worker))
        : [...state.workers, event.worker];
      return { ...state, workers };
    }
    case "totals":
      return { ...state, sources: event.sources, facts: event.facts, costUsd: event.costUsd };
    case "progress":
      return { ...state, progress: event.value };
  }
}

/** The state after every timeline entry up to `elapsed` seconds; newest log line first. */
export function analysisAt(timeline: TimelineEntry[], elapsed: number): AnalysisState {
  return timeline
    .filter((entry) => entry.at <= elapsed)
    .reduce(
      (state, entry) => ({
        ...entry.events.reduce(applyEvent, state),
        log: [{ at: entry.at, message: entry.message }, ...state.log],
      }),
      initialAnalysisState
    );
}

const worker = (name: string, status: Status, progress: number, note: string): AnalysisEvent => ({
  type: "worker",
  worker: { name, status, progress, note },
});

/** About 40 seconds end to end, so the whole flow can be watched in a review. */
export const mockTimeline: TimelineEntry[] = [
  { at: 0, message: "Started topic_analyzer", events: [{ type: "progress", value: 0.02 }] },
  {
    at: 4,
    message: "Decided: series of 3 videos",
    events: [
      {
        type: "decision",
        format: "series",
        videos: 3,
        reason: "Wide topic, 3 prerequisites, ~70 min of material",
      },
      { type: "step", step: "analyze", status: "done" },
      { type: "step", step: "research", status: "running" },
      { type: "totals", sources: 0, facts: 0, costUsd: 0.03 },
      { type: "progress", value: 0.15 },
    ],
  },
  {
    at: 7,
    message: "Planner wrote 7 research questions",
    events: [
      worker("Web search", "running", 0.2, "Searching"),
      worker("Docs", "running", 0.1, "Reading"),
      worker("GitHub", "not_started", 0, "Queued"),
      worker("Papers", "not_started", 0, "Queued"),
      { type: "progress", value: 0.2 },
    ],
  },
  {
    at: 13,
    message: "Web search merged 6 sources, 2 duplicates removed",
    events: [
      worker("Web search", "done", 1, "6 sources · done"),
      worker("GitHub", "running", 0.2, "Reading 2 repos"),
      { type: "totals", sources: 6, facts: 9, costUsd: 0.11 },
      { type: "progress", value: 0.35 },
    ],
  },
  {
    at: 17,
    message: "Docs worker saved 3 pages on interrupt()",
    events: [
      worker("Docs", "done", 1, "3 pages · done"),
      worker("GitHub", "running", 0.55, "Reading 2 repos"),
      { type: "totals", sources: 9, facts: 14, costUsd: 0.17 },
      { type: "progress", value: 0.45 },
    ],
  },
  {
    at: 22,
    message: "GitHub worker read the langgraph examples",
    events: [
      worker("GitHub", "done", 1, "2 repos · done"),
      worker("Papers", "running", 0.4, "Reading 1 paper"),
      { type: "totals", sources: 11, facts: 17, costUsd: 0.21 },
      { type: "progress", value: 0.55 },
    ],
  },
  {
    at: 26,
    message: "Papers worker found nothing new",
    events: [
      worker("Papers", "done", 1, "0 new · done"),
      { type: "step", step: "research", status: "done" },
      { type: "step", step: "fact_check", status: "running" },
      { type: "progress", value: 0.65 },
    ],
  },
  {
    at: 32,
    message: "Fact check flagged 1 claim with a weak source",
    events: [
      { type: "totals", sources: 11, facts: 24, costUsd: 0.29 },
      { type: "step", step: "fact_check", status: "done" },
      { type: "step", step: "plan", status: "running" },
      { type: "progress", value: 0.8 },
    ],
  },
  {
    at: 38,
    message: "Episode plan ready for your review",
    events: [
      { type: "totals", sources: 11, facts: 24, costUsd: 0.34 },
      { type: "step", step: "plan", status: "needs_you" },
      { type: "progress", value: 1 },
    ],
  },
];

export const mockDuration = mockTimeline[mockTimeline.length - 1].at;
