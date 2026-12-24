import { notFound } from "next/navigation";

import { getVideo } from "@/lib/mock";

/** The topic and video named in a video page's URL, or a 404. */
export async function loadVideo(params: Promise<{ topicId: string; videoId: string }>) {
  const { topicId, videoId } = await params;
  const found = getVideo(topicId, videoId);
  if (!found) notFound();
  return found;
}
