import type { Metadata } from "next";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { loadVideo } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { RenderPanel } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-panel";
import { RerenderButton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/rerender-button";
import { StageEmpty } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/stage-empty";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { Button } from "@/components/ui/button";
import { getJob } from "@/lib/api";
import { scripts, videoParams } from "@/lib/mock";
import { renders, sceneTimeline } from "@/lib/mock-media";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Render · Zais" };

export function generateStaticParams() {
  return videoParams();
}

type RenderPageProps = PageProps<"/topics/[topicId]/videos/[videoId]/render">;

export default function RenderPage({ params, searchParams }: RenderPageProps) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <RenderStage params={params} searchParams={searchParams} />
    </Suspense>
  );
}

/** The render job named in the URL (`?job=`), if there is one. Read per request. */
async function renderJob(searchParams: RenderPageProps["searchParams"]) {
  const { job } = await searchParams;
  if (typeof job !== "string") return null;
  await connection();
  return getJob(job);
}

async function RenderStage({ params, searchParams }: RenderPageProps) {
  const { topic, video } = await loadVideo(params);
  const render = renders[video.id];
  const job = await renderJob(searchParams);

  const actions = render ? (
    <>
      <RerenderButton scenePosition={render.scenePosition ?? 1} />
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
      {job?.error && (
        <p role="alert" className="text-sm text-destructive">
          Couldn&apos;t load that render job, so the critic log shows the last render.
        </p>
      )}
      {render ? (
        <RenderPanel timeline={sceneTimeline(video.id)} render={render} job={job?.data} />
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
