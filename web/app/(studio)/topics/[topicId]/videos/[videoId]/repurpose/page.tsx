import type { Metadata } from "next";
import { Suspense } from "react";

import { loadVideo } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { CopyButton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/repurpose/copy-button";
import { StageEmpty } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/stage-empty";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatClock } from "@/lib/format";
import { scripts, videoParams } from "@/lib/mock";
import {
  fitsLimit,
  type LimitCheck,
  type MockPost,
  type MockShort,
  repurposed,
} from "@/lib/mock-media";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Repurpose · Zais" };

export function generateStaticParams() {
  return videoParams();
}

export default function RepurposePage({
  params,
}: PageProps<"/topics/[topicId]/videos/[videoId]/repurpose">) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <RepurposeStage params={params} />
    </Suspense>
  );
}

async function RepurposeStage({
  params,
}: Pick<PageProps<"/topics/[topicId]/videos/[videoId]/repurpose">, "params">) {
  const { topic, video } = await loadVideo(params);
  const assets = repurposed[video.id];

  // Mock for M2: these buttons start repurpose jobs once M9 lands.
  const actions = assets ? (
    <>
      <Button variant="outline">Regenerate all</Button>
      <Button>Download pack</Button>
    </>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="repurpose"
        summary={videoSummary(scripts[video.id] ?? [])}
        actions={actions}
      />
      {assets ? (
        <>
          <ShortsCard shorts={assets.shorts} />
          <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(19rem,100%),1fr))] gap-5">
            {assets.posts.map((post) => (
              <li key={post.platform} className="flex flex-col *:flex-1">
                <PostCard post={post} />
              </li>
            ))}
          </ul>
        </>
      ) : (
        <StageEmpty
          title="Nothing to repurpose yet"
          description="Shorts and posts for every platform are made from the finished render."
          action={{ label: "Go to render", href: videoHref(topic.id, video.id, "render") }}
        />
      )}
    </>
  );
}

function ShortsCard({ shorts }: { shorts: MockShort[] }) {
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <CardTitle className="text-base font-semibold">
            <h2>Shorts + Reels</h2>
          </CardTitle>
          <CardDescription className="mt-1 text-[13px]">
            Moments picked from the script, cut and reframed to 9:16 with captions
          </CardDescription>
        </div>
        <Badge variant="outline" className="text-zinc-700">
          {shorts.length} clips
        </Badge>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-wrap gap-4">
          {shorts.map((short) => (
            <li key={short.title} className="flex flex-[1_1_16rem] items-start gap-3.5">
              <div
                aria-hidden
                className="flex aspect-[9/16] w-27 shrink-0 items-end rounded-md bg-zinc-950 p-2 text-[11px] leading-tight font-semibold text-zinc-50"
              >
                {short.caption}
              </div>
              <div className="flex min-w-0 flex-col gap-1.5">
                <h3 className="font-semibold">{short.title}</h3>
                <p className="font-mono text-xs text-muted-foreground">
                  {formatClock(short.start)} – {formatClock(short.end)}
                </p>
                <p className="text-[13px] leading-normal text-muted-foreground">{short.why}</p>
                <div className="flex gap-1.5 pt-1">
                  <Button variant="outline" size="sm">
                    Preview
                  </Button>
                  <Button variant="outline" size="sm">
                    Trim
                  </Button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

/** "5 posts · max 262 / 280", "1,240 / 3,000 chars", "Title 35 / 100 · 4 chapters". */
function formatLimit(check: LimitCheck): string {
  const count = `${check.current.toLocaleString("en-US")} / ${check.max.toLocaleString("en-US")}`;
  const text = [check.before, count, check.unit].filter(Boolean).join(" ");
  return check.after ? `${text} · ${check.after}` : text;
}

function PostCard({ post }: { post: MockPost }) {
  const fits = fitsLimit(post.check);
  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-2">
        <CardTitle className="text-base font-semibold">
          <h2>{post.name}</h2>
        </CardTitle>
        <StatusBadge status={fits ? "done" : "needs_you"}>{fits ? "Fits" : "Too long"}</StatusBadge>
      </CardHeader>
      <CardContent className="flex-1 gap-3">
        <p className="flex-1 rounded-md border bg-zinc-50 p-3 text-[13px] leading-relaxed whitespace-pre-line">
          {post.body}
        </p>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-xs text-muted-foreground">{formatLimit(post.check)}</span>
          <div className="flex gap-1.5">
            <CopyButton text={post.body} label={post.name} />
            <Button variant="outline" size="sm">
              Regenerate
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
