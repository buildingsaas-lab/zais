import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { loadVideo } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { StageEmpty } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/stage-empty";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { VoicePanel } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/voice/voice-panel";
import { Button } from "@/components/ui/button";
import { scripts, videoParams } from "@/lib/mock";
import { sceneTimeline } from "@/lib/mock-media";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Voiceover · Zais" };

export function generateStaticParams() {
  return videoParams();
}

export default function VoicePage({ params }: PageProps<"/topics/[topicId]/videos/[videoId]/voice">) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <VoiceStage params={params} />
    </Suspense>
  );
}

async function VoiceStage({
  params,
}: Pick<PageProps<"/topics/[topicId]/videos/[videoId]/voice">, "params">) {
  const { topic, video } = await loadVideo(params);
  const timeline = sceneTimeline(video.id);
  const hasClips = timeline.some((entry) => entry.clip);
  const staleCount = timeline.filter((entry) => entry.clip?.stale).length;

  // Mock for M2: "Regenerate changed" re-synthesises only stale clips once M7 lands.
  const actions = hasClips ? (
    <>
      <Button variant="outline" disabled={staleCount === 0}>
        Regenerate changed{staleCount > 0 && ` (${staleCount})`}
      </Button>
      <Button asChild>
        <Link href={videoHref(topic.id, video.id, "render")}>Continue to render</Link>
      </Button>
    </>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="voice"
        summary={videoSummary(scripts[video.id] ?? [])}
        actions={actions}
      />
      {hasClips ? (
        <VoicePanel timeline={timeline} />
      ) : (
        <StageEmpty
          title="No voiceover yet"
          description="Each scene gets its own clip with word timings once you approve the script."
          action={{ label: "Go to script", href: videoHref(topic.id, video.id, "script") }}
        />
      )}
    </>
  );
}
