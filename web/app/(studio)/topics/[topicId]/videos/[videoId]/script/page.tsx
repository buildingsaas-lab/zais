import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { loadVideo } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { ScriptEditor } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/script/script-editor";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { StatusBadge } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { scripts, videoParams } from "@/lib/mock";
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
  const { topic, video } = await loadVideo(params);
  const scenes = scripts[video.id] ?? [];
  const status = video.stages.script;

  // Mock for M2: these buttons don't save yet. Approve resumes the LangGraph interrupt in M6.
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
        summary={videoSummary(scenes)}
        actions={actions}
      />
      {scenes.length > 0 ? (
        <ScriptEditor scenes={scenes} sources={topic.sources} readOnly={status === "done"} />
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
