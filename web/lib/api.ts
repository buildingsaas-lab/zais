import createClient from "openapi-fetch";

import type { components, paths } from "@/lib/api-types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * Typed client for the Zais API. Paths, bodies and responses come from the generated
 * `lib/api-types.ts`: run `make api-types` after changing the API.
 */
export const api = createClient<paths>({ baseUrl: API_URL });

type Schemas = components["schemas"];

/** The one status vocabulary shared with the API: done, needs_you, running, not_started, failed. */
export type Status = Schemas["Status"];
export type HealthResponse = Schemas["HealthResponse"];
export type TopicCreate = Schemas["TopicCreate"];
export type TopicSummary = Schemas["TopicSummary"];
export type TopicDetail = Schemas["TopicDetail"];
export type VideoSummary = Schemas["VideoSummary"];
export type ResearchPack = Schemas["ResearchPack"];
export type ResearchFact = Schemas["ResearchFact"];
export type ResearchSource = Schemas["ResearchSource"];
export type Verdict = Schemas["Verdict"];
export type VideoDetail = Schemas["VideoDetail"];
export type VideoFormat = Schemas["VideoFormat"];
export type VideoRef = Schemas["VideoRef"];
export type ShortMoment = Schemas["ShortMoment"];
export type ScriptView = Schemas["ScriptView"];
export type SceneOut = Schemas["SceneOut"];
export type SceneEdit = Schemas["SceneEdit"];
export type SceneVisual = Schemas["SceneVisual"];
export type TopicFormat = Schemas["TopicFormat"];
export type VoiceoverView = Schemas["VoiceoverView"];
export type VoiceScene = Schemas["VoiceScene"];
export type ClipOut = Schemas["ClipOut"];
export type VoiceSettings = Schemas["VoiceSettings"];
export type WordTiming = Schemas["WordTiming"];
export type RenderView = Schemas["RenderView"];
export type RenderScene = Schemas["RenderScene"];
export type RenderOut = Schemas["RenderOut"];
export type RenderSettings = Schemas["RenderSettings"];
export type LogoOut = Schemas["LogoOut"];
export type ShownLogo = Schemas["ShownLogo"];
export type LogoBox = Schemas["LogoBox"];
/** The brand's built-in mark, which videos show until a logo is the default. */
export const BRAND_MARK_URL = `${API_URL}/logos/mark`;
export type VisualState = RenderScene["visual_state"];
/** The single-video-or-series call and the scored rubric behind it. */
export type TopicDecision = Schemas["TopicDecision"];
export type DecisionSignal = Schemas["DecisionSignal"];
export type JobDetail = Schemas["JobDetail"];
export type JobSummary = Schemas["JobSummary"];
export type JobEventRecord = Schemas["JobEventRecord"];
/** Anything a job sends while it runs; `type` says which. */
export type JobEvent = JobEventRecord["event"];

/** Returns the API health, or null when the API can't be reached. */
export async function getHealth(): Promise<HealthResponse | null> {
  try {
    const { data } = await api.GET("/health", { cache: "no-store" });
    return data ?? null;
  } catch {
    return null;
  }
}

/** What a server component gets back: the data, or why there isn't any. */
export type Loaded<T> = { data: T; error?: never } | { data?: never; error: "not_found" | "unavailable" };

async function load<T>(request: () => Promise<{ data?: T; response: Response }>): Promise<Loaded<T>> {
  try {
    const { data, response } = await request();
    if (data !== undefined) return { data };
    return { error: response.status === 404 ? "not_found" : "unavailable" };
  } catch {
    return { error: "unavailable" };
  }
}

export function listTopics(): Promise<Loaded<TopicSummary[]>> {
  return load(() => api.GET("/topics", { cache: "no-store" }));
}

export function getTopic(topicId: string): Promise<Loaded<TopicDetail>> {
  return load(() =>
    api.GET("/topics/{topic_id}", { params: { path: { topic_id: topicId } }, cache: "no-store" })
  );
}

export function getResearch(topicId: string): Promise<Loaded<ResearchPack>> {
  return load(() =>
    api.GET("/topics/{topic_id}/research", {
      params: { path: { topic_id: topicId } },
      cache: "no-store",
    })
  );
}

export function getVideo(videoId: string): Promise<Loaded<VideoDetail>> {
  return load(() =>
    api.GET("/videos/{video_id}", { params: { path: { video_id: videoId } }, cache: "no-store" })
  );
}

export function getScript(videoId: string): Promise<Loaded<ScriptView>> {
  return load(() =>
    api.GET("/videos/{video_id}/script", {
      params: { path: { video_id: videoId } },
      cache: "no-store",
    })
  );
}

export function getVoiceover(videoId: string): Promise<Loaded<VoiceoverView>> {
  return load(() =>
    api.GET("/videos/{video_id}/voiceover", {
      params: { path: { video_id: videoId } },
      cache: "no-store",
    })
  );
}

export function getRender(videoId: string): Promise<Loaded<RenderView>> {
  return load(() =>
    api.GET("/videos/{video_id}/render", {
      params: { path: { video_id: videoId } },
      cache: "no-store",
    })
  );
}

export function getJob(jobId: string): Promise<Loaded<JobDetail>> {
  return load(() =>
    api.GET("/jobs/{job_id}", { params: { path: { job_id: jobId } }, cache: "no-store" })
  );
}
