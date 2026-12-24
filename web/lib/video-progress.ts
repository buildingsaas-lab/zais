import type { Status } from "@/lib/api";
import { STAGES, type MockVideo, type Stage } from "@/lib/mock";

/** Where a video is in Script → Voiceover → Render → Repurpose, and what to do next. */
export type VideoProgress = {
  /** The first stage that isn't done, or null when every stage is done. */
  stage: Stage | null;
  status: Status;
  /** Short label, e.g. "Script needs you", "Rendering", "Published". */
  label: string;
  /** Longer line for the topic page, e.g. "Script waiting for your review". */
  detail: string;
  /** Call to action, e.g. "Review script". */
  action: string;
};

const RUNNING_LABEL: Record<Stage, string> = {
  script: "Writing script",
  voice: "Recording voiceover",
  render: "Rendering",
  repurpose: "Repurposing",
};

export function videoProgress(video: MockVideo): VideoProgress {
  const current = STAGES.find(({ key }) => video.stages[key] !== "done");
  if (!current) {
    const detail = video.runtime ? `Published · ${video.runtime}` : "Published";
    return { stage: null, status: "done", label: "Published", detail, action: "View" };
  }

  const status = video.stages[current.key];
  const name = current.tab.toLowerCase();
  switch (status) {
    case "needs_you":
      return {
        stage: current.key,
        status,
        label: `${current.label} needs you`,
        detail: `${current.tab} waiting for your review`,
        action: `Review ${name}`,
      };
    case "running":
      return {
        stage: current.key,
        status,
        label: RUNNING_LABEL[current.key],
        detail: `${RUNNING_LABEL[current.key]}…`,
        action: "Watch progress",
      };
    case "failed":
      return {
        stage: current.key,
        status,
        label: `${current.label} failed`,
        detail: `${current.tab} failed`,
        action: "See what failed",
      };
    default:
      return current.key === "script"
        ? { stage: "script", status, label: "Not started", detail: "Not started", action: "Write script" }
        : {
            stage: current.key,
            status,
            label: `Ready for ${name}`,
            detail: `Ready for ${name}`,
            action: `Start ${name}`,
          };
  }
}

/** The path every stage page of a video starts with. */
export function videoPath(topicId: string, videoId: string): string {
  return `/topics/${topicId}/videos/${videoId}`;
}

/** The video's page for a stage; with no stage (all done), the last one: Repurpose. */
export function videoHref(topicId: string, videoId: string, stage: Stage | null): string {
  return `${videoPath(topicId, videoId)}/${stage ?? "repurpose"}`;
}
