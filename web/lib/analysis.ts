/**
 * The Analyzing screen's state, folded from the analysis job's events (`applyEvent`).
 * The events come from the API (`JobEvent`); the worker that sends them is in `workers/`.
 */
import type { JobEvent, JobEventRecord, Status } from "@/lib/api";

export const ANALYSIS_STEPS = [
  { key: "analyze", title: "Topic analysis", description: "Scope, depth and prerequisites scored" },
  { key: "research", title: "Research", description: "Up to four workers in parallel: web, docs, GitHub, papers" },
  {
    key: "fact_check",
    title: "Fact check",
    description: "Every fact checked against its source; weak ones go back to research",
  },
  {
    key: "plan",
    title: "Episode plan",
    description: "Title, outcomes and outline for each video",
  },
] as const;

export type AnalysisStep = (typeof ANALYSIS_STEPS)[number]["key"];

/** A shorts-only topic's last step: its shorts are planned instead of episodes. */
const SHORTS_PLAN = {
  key: "plan",
  title: "Shorts plan",
  description: "Title, hook and one idea for each of up to 3 shorts",
} as const;

/** The steps the Analyzing screen lists, for a topic of long videos or of shorts only. */
export function analysisSteps(shortsOnly: boolean) {
  return shortsOnly ? ANALYSIS_STEPS.map((step) => (step.key === "plan" ? SHORTS_PLAN : step)) : ANALYSIS_STEPS;
}

type EventOf<T extends JobEvent["type"]> = Extract<JobEvent, { type: T }>;

export type AnalysisState = {
  steps: Record<AnalysisStep, Status>;
  decision: EventOf<"decision"> | null;
  workers: EventOf<"worker">[];
  /** Newest first. `id` is the event's id; `at` its time. */
  log: { id: string; at: string; message: string }[];
  sources: number;
  facts: number;
  costUsd: number;
  budgetUsd: number;
  progress: number;
};

export const initialAnalysisState: AnalysisState = {
  steps: { analyze: "not_started", research: "not_started", fact_check: "not_started", plan: "not_started" },
  decision: null,
  workers: [],
  log: [],
  sources: 0,
  facts: 0,
  costUsd: 0,
  budgetUsd: 0,
  progress: 0,
};

export function applyEvent(state: AnalysisState, { id, event }: JobEventRecord): AnalysisState {
  switch (event.type) {
    case "step":
      return { ...state, steps: { ...state.steps, [event.step]: event.status } };
    case "decision":
      return { ...state, decision: event };
    case "worker": {
      // Replace the worker with the same name, or add it at the end.
      const isKnown = state.workers.some((worker) => worker.name === event.name);
      const workers = isKnown
        ? state.workers.map((worker) => (worker.name === event.name ? event : worker))
        : [...state.workers, event];
      return { ...state, workers };
    }
    case "research_totals":
      return { ...state, sources: event.sources, facts: event.facts };
    case "usage":
      return { ...state, costUsd: event.cost_usd, budgetUsd: event.budget_usd };
    case "progress":
      return { ...state, progress: event.value };
    case "log":
      return { ...state, log: [{ id, at: event.at, message: event.title }, ...state.log] };
    case "job":
    case "render_attempt":
      return state;
  }
}

export function analysisState(records: JobEventRecord[], budgetUsd: number): AnalysisState {
  return records.reduce(applyEvent, { ...initialAnalysisState, budgetUsd });
}
