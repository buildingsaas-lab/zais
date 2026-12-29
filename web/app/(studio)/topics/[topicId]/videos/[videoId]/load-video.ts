import { notFound } from "next/navigation";
import { connection } from "next/server";

import {
  getVideo as getApiVideo,
  type ShortMoment,
  type Status,
  type TopicFormat,
  type VideoRef,
} from "@/lib/api";
import { getVideo as getSampleVideo, type Stage } from "@/lib/mock";

/** What every video page needs, whether the video is a sample or comes from the API. */
export type VideoPage = {
  topic: { id: string; title: string; format: TopicFormat };
  video: {
    id: string;
    episode: number;
    title: string;
    stages: Record<Stage, Status>;
    /** A short: the long video it was made from (none for a shorts-only topic's short), and
     * what it was planned as. */
    short?: { parent: VideoRef | null; moment: ShortMoment | null };
    /** A long video's shorts. */
    shorts?: VideoRef[];
  };
  isSample: boolean;
};

/** The topic and video named in a video page's URL, or a 404. Throws if the API is down
 * (the page's error boundary offers a retry). */
export async function loadVideo(
  params: Promise<{ topicId: string; videoId: string }>
): Promise<VideoPage> {
  const { topicId, videoId } = await params;
  const sample = getSampleVideo(topicId, videoId);
  if (sample) return { ...sample, isSample: true };

  await connection();
  const found = await getApiVideo(videoId);
  if (found.error === "not_found" || found.data?.topic_id !== topicId) notFound();
  if (found.error) throw new Error("The API isn't answering");
  const video = found.data;
  return {
    topic: { id: video.topic_id, title: video.topic_title, format: video.topic_format ?? "single" },
    video: {
      id: video.id,
      episode: video.episode,
      title: video.title,
      stages: video.stages,
      short:
        video.format === "short" ? { parent: video.parent ?? null, moment: video.short ?? null } : undefined,
      shorts: video.shorts ?? [],
    },
    isSample: false,
  };
}
