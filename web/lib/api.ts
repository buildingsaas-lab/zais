import createClient from "openapi-fetch";

import type { components, paths } from "@/lib/api-types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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

/** Returns the API health, or null when the API can't be reached. */
export async function getHealth(): Promise<HealthResponse | null> {
  try {
    const { data } = await api.GET("/health", { cache: "no-store" });
    return data ?? null;
  } catch {
    return null;
  }
}
