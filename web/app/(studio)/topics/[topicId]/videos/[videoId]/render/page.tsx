import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Unavailable } from "@/app/(studio)/unavailable";
import { JobProgress } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/job-progress";
import {
  loadVideo,
  type VideoPage,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { LiveRenderPanel } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/live-render-panel";
import {
  RenderVideo,
  WriteScenes,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-actions";
import { RenderPanel } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-panel";
import { StageEmpty } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/stage-empty";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { getJob, getRender, type JobDetail, type JobSummary, type RenderView } from "@/lib/api";
import { formatClock } from "@/lib/format";
import { scripts, videoParams } from "@/lib/mock";
import { renders, sceneTimeline } from "@/lib/mock-media";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Render · Zais" };

export function generateStaticParams() {
  return videoParams();
}

type RenderPageProps = PageProps<"/topics/[topicId]/videos/[videoId]/render">;

export default function RenderPage({ params }: RenderPageProps) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <RenderStage params={params} />
    </Suspense>
  );
}

async function RenderStage({ params }: Pick<RenderPageProps, "params">) {
  const page = await loadVideo(params);
  return page.isSample ? <SampleRender page={page} /> : <LiveRender page={page} />;
}

const WRITING = {
  title: "Writing the scenes",
  description:
    "Claude Code writes each scene, three at a time, checking it and looking at its frames. Scenes that are current are kept. You can leave this page.",
};

/** A video from the API: each scene written, then the render and its critic log. */
async function LiveRender({ page }: { page: VideoPage }) {
  const { topic, video } = page;
  const loaded = await getRender(video.id);
  if (loaded.error) return <Unavailable what="this render" />;
  const view = loaded.data;
  const [sceneJob, renderJob] = await Promise.all([busyJob(view.scene_job), busyJob(view.render_job)]);
  const isBusy = view.status === "running";
  const isRendered = view.render?.status === "done" && view.render.current;

  const actions = view.script_approved ? (
    <>
      {view.to_write > 0 && (
        <WriteScenes
          videoId={video.id}
          toWrite={view.to_write}
          budget={view.write_budget_usd}
          isBusy={isBusy}
        />
      )}
      {isRendered ? (
        <Button asChild>
          <Link href={videoHref(topic.id, video.id, "repurpose")}>Continue to repurpose</Link>
        </Button>
      ) : (
        <RenderVideo videoId={video.id} hasRender={Boolean(view.render)} disabled={!view.can_render} />
      )}
    </>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="render"
        summary={liveSummary(view)}
        actions={actions}
      />
      {sceneJob && <JobProgress job={sceneJob} {...WRITING} />}
      {view.script_approved ? (
        <>
          {view.blockers.length > 0 && !isBusy && (
            <NotReady
              blockers={view.blockers}
              voiceHref={video.stages.voice === "done" ? null : videoHref(topic.id, video.id, "voice")}
            />
          )}
          <LiveRenderPanel view={view} renderJob={renderJob} isVertical={Boolean(video.short)} />
        </>
      ) : (
        <StageEmpty
          title="No render yet"
          description="Once the script is approved, each scene gets a voiceover clip and is written as an animated scene, then the video renders."
          action={{ label: "Go to script", href: videoHref(topic.id, video.id, "script") }}
        />
      )}
    </>
  );
}

/** The job to follow live, while it is queued or running. */
async function busyJob(job: JobSummary | null): Promise<JobDetail | null> {
  if (!job || (job.status !== "running" && job.status !== "not_started")) return null;
  return (await getJob(job.id)).data ?? null;
}

function NotReady({ blockers, voiceHref }: { blockers: string[]; voiceHref: string | null }) {
  return (
    <Card className="max-w-3xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Before it can render</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="gap-2">
        <ul className="list-disc pl-5 text-sm">
          {blockers.map((blocker) => (
            <li key={blocker}>{blocker}</li>
          ))}
        </ul>
        {voiceHref && (
          <Link href={voiceHref} className="text-sm font-medium underline underline-offset-4">
            Go to voiceover
          </Link>
        )}
      </CardContent>
    </Card>
  );
}

function liveSummary(view: RenderView): string {
  const last = view.scenes.at(-1);
  const length =
    last?.start != null && last.duration != null ? formatClock(last.start + last.duration) : null;
  const written = view.scenes.filter((scene) => scene.visual_state === "ready").length;
  return [
    `${view.scenes.length} scenes`,
    length,
    `${written} of ${view.scenes.length} written`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** A sample video from the mock data. */
function SampleRender({ page }: { page: VideoPage }) {
  const { topic, video } = page;
  const render = renders[video.id];

  const actions =
    render?.status === "done" ? (
      <Button asChild>
        <Link href={videoHref(topic.id, video.id, "repurpose")}>Continue to repurpose</Link>
      </Button>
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
