/** The Render screen's critic log: from mock data, or folded from a render job's events. */
import type { JobEventRecord, Status } from "@/lib/api";
import { jobState } from "@/lib/job-events";

export type CriticEntry = { status: Status; title: string; detail: string };

export type RenderCritic = {
  status: Status;
  /** Which try of the critic loop this is; the loop stops at `maxAttempts`. */
  attempt: number;
  maxAttempts: number;
  /** Scene the critic is working on, when it is working on one. */
  scenePosition: number | null;
  log: CriticEntry[];
};

export function criticFromEvents(records: JobEventRecord[]): RenderCritic {
  const events = records.map((record) => record.event);
  const attempts = events.flatMap((event) => (event.type === "render_attempt" ? [event] : []));
  const latest = attempts.at(-1);
  const log = events.flatMap((event) =>
    event.type === "log"
      ? [{ status: event.status ?? "running", title: event.title, detail: event.detail ?? "" }]
      : []
  );
  return {
    status: jobState(records).status,
    attempt: latest?.attempt ?? 0,
    maxAttempts: latest?.max_attempts ?? 3,
    scenePosition: latest?.scene_position ?? null,
    log,
  };
}
