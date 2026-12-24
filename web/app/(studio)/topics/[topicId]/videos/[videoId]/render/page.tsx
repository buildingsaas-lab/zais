import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { loadVideo } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { RenderPanel } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-panel";
import { StageEmpty } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/stage-empty";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { Button } from "@/components/ui/button";
import { scripts, videoParams } from "@/lib/mock";
import { renders, sceneTimeline } from "@/lib/mock-media";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Render · Zais" };

export function generateStaticParams() {
  return videoParams();
}

export default function RenderPage({ params }: PageProps<"/topics/[topicId]/videos/[videoId]/render">) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <RenderStage params={params} />
    </Suspense>
  );
}

async function RenderStage({
  params,
}: Pick<PageProps<"/topics/[topicId]/videos/[videoId]/render">, "params">) {
  const { topic, video } = await loadVideo(params);
  const render = renders[video.id];

  // Mock for M2: "Re-render scene" queues a render job once M8 lands.
  const actions = render ? (
    <>
      <Button variant="outline">Re-render scene</Button>
      {render.status === "done" && (
        <Button asChild>
          <Link href={videoHref(topic.id, video.id, "repurpose")}>Continue to repurpose</Link>
        </Button>
      )}
    </>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="render"
        summary={videoSummary(scripts[video.id] ?? [])}
        actions={actions}
      />
      {render ? (
        <RenderPanel timeline={sceneTimeline(video.id)} render={render} />
      ) : (
        <StageEmpty
          title="No render yet"
          description="The video renders once every scene has a voiceover clip, then a critic checks the frames."
          action={{ label: "Go to voiceover", href: videoHref(topic.id, video.id, "voice") }}
        />
      )}
    </>
  );
}
