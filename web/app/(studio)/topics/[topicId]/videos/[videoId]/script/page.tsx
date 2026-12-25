import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Unavailable } from "@/app/(studio)/unavailable";
import {
  loadVideo,
  type VideoPage,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { ReviewActions } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/script/review-actions";
import {
  type EditorScene,
  ScriptEditor,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/script/script-editor";
import {
  ScriptReview,
  type VideoKind,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/script/script-review";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { StatusBadge } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getJob, getScript, type ScriptView, type ShortMoment } from "@/lib/api";
import { countWords, formatMinutes, readingSeconds } from "@/lib/format";
import { getTopic, type MockScene, scripts, videoParams } from "@/lib/mock";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Script · Zais" };

export function generateStaticParams() {
  return videoParams();
}

export default function ScriptPage({ params }: PageProps<"/topics/[topicId]/videos/[videoId]/script">) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <ScriptStage params={params} />
    </Suspense>
  );
}

async function ScriptStage({
  params,
}: Pick<PageProps<"/topics/[topicId]/videos/[videoId]/script">, "params">) {
  const page = await loadVideo(params);
  return page.isSample ? <SampleScript page={page} /> : <LiveScript page={page} />;
}

/** A video from the API: its real script, written by the script graph. */
async function LiveScript({ page }: { page: VideoPage }) {
  const { topic, video } = page;
  const script = await getScript(video.id);
  if (script.error) return <Unavailable what="this script" />;
  const view = script.data;
  const job = view.status === "running" && view.job ? (await getJob(view.job.id)).data : null;

  const actions = view.in_review ? (
    <ReviewActions
      videoId={video.id}
      voiceHref={videoHref(topic.id, video.id, "voice")}
      revisionsLeft={view.revisions_left}
    />
  ) : view.status === "done" ? (
    <StatusBadge status="done">Approved</StatusBadge>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="script"
        summary={liveSummary(view, Boolean(video.short))}
        actions={actions}
      />
      {video.short?.moment && <ShortMomentCard moment={video.short.moment} />}
      <ScriptReview script={view} job={job ?? null} kind={videoKind(video)} />
    </>
  );
}

function videoKind(video: VideoPage["video"]): VideoKind {
  if (video.short) return "short";
  return (video.shorts ?? []).length > 0 ? "long-with-shorts" : "long";
}

/** What a short tells: the hook it opens on, why the moment works, and where it comes from. */
function ShortMomentCard({ moment }: { moment: ShortMoment }) {
  const from = moment.scenes.length === 1 ? "scene" : "scenes";
  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>The moment</h2>
        </CardTitle>
        <CardDescription>
          From the long video&apos;s {from} {moment.scenes.join(", ")} · written for 9:16, up to 60 s
        </CardDescription>
      </CardHeader>
      <CardContent>
        <dl className="grid gap-2 text-sm sm:grid-cols-[6rem_1fr]">
          <dt className="text-muted-foreground">Hook</dt>
          <dd className="font-medium">{moment.hook}</dd>
          <dt className="text-muted-foreground">Why it works</dt>
          <dd>{moment.why}</dd>
        </dl>
      </CardContent>
    </Card>
  );
}

function liveSummary(script: ScriptView, isShort: boolean): string {
  const source = isShort ? "from its long video's moment" : "uses the topic's shared research pack";
  if (script.status === "running") return `Writing the script · ${source}`;
  if (script.scenes.length === 0) return `No script yet · ${source}`;
  const words = script.scenes.reduce((total, scene) => total + countWords(scene.narration), 0);
  const seconds = readingSeconds(words);
  const length = isShort ? `${seconds} s` : formatMinutes(seconds);
  return `${script.scenes.length} scenes · ${length} · ${words} words · ${source}`;
}

/** A sample video from the mock data: edits stay in the page. */
function SampleScript({ page }: { page: VideoPage }) {
  const { topic, video } = page;
  const sources = getTopic(topic.id)?.sources ?? [];
  const scenes = (scripts[video.id] ?? []).map((scene) => sampleScene(scene, sources));
  const status = video.stages.script;

  const actions =
    status === "needs_you" ? (
      <>
        <Button variant="outline">Request changes</Button>
        <Button asChild>
          <Link href={videoHref(topic.id, video.id, "voice")}>Approve + make voiceover</Link>
        </Button>
      </>
    ) : status === "done" ? (
      <StatusBadge status="done">Approved</StatusBadge>
    ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="script"
        summary={videoSummary(scripts[video.id] ?? [])}
        actions={actions}
      />
      {scenes.length > 0 ? (
        <ScriptEditor scenes={scenes} readOnly={status === "done"} />
      ) : (
        <Card className="max-w-xl">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              <h2>No script yet</h2>
            </CardTitle>
            <CardDescription>
              Zais writes the script from the topic&apos;s research pack, then waits for your review.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button className="self-start">Write script</Button>
          </CardContent>
        </Card>
      )}
    </>
  );
}

function sampleScene(scene: MockScene, sources: { id: string; title: string }[]): EditorScene {
  return {
    id: scene.id,
    position: scene.position,
    title: scene.title,
    narration: scene.narration,
    visual: scene.visual,
    seconds: scene.duration,
    highlightWord: scene.highlightWord,
    claims: scene.claims.map((claim) => ({
      text: claim.text,
      source: { title: sources.find((source) => source.id === claim.sourceId)?.title ?? claim.sourceId },
      flagged: claim.flagged,
    })),
    flaggedSentences: [],
  };
}
