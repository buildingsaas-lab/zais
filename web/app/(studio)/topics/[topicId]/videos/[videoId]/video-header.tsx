import { cn } from "cn";
import Link from "next/link";

import { StatusDot, statusLabel } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { formatMinutes } from "@/lib/format";
import type { VideoPage } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { type MockScene, STAGES, type Stage } from "@/lib/mock";
import { videoHref } from "@/lib/video-progress";

type HeaderTopic = VideoPage["topic"];
type HeaderVideo = VideoPage["video"];

export function videoTitle(topic: HeaderTopic, video: HeaderVideo): string {
  if (video.short) return video.title;
  return topic.format === "series" ? `Ep ${video.episode} · ${video.title}` : video.title;
}

/** "6 scenes · ~20 min · uses the topic's shared research pack". */
export function videoSummary(scenes: MockScene[]): string {
  if (scenes.length === 0) return "No script yet · uses the topic's shared research pack";
  const seconds = scenes.reduce((total, scene) => total + scene.duration, 0);
  return `${scenes.length} scenes · ${formatMinutes(seconds)} · uses the topic's shared research pack`;
}

/**
 * Top of every video stage page: breadcrumb, title with this page's actions, and the
 * stage tabs (Script · Voiceover · Render · Repurpose), each with its status dot.
 */
export function VideoHeader({
  topic,
  video,
  stage,
  summary,
  actions,
}: {
  topic: HeaderTopic;
  video: HeaderVideo;
  stage: Stage;
  summary: string;
  actions?: React.ReactNode;
}) {
  return (
    <header className="flex flex-col gap-3.5">
      <Breadcrumb>
        <BreadcrumbList>
          <BreadcrumbItem>
            <BreadcrumbLink asChild>
              <Link href="/topics">Topics</Link>
            </BreadcrumbLink>
          </BreadcrumbItem>
          <BreadcrumbSeparator />
          <BreadcrumbItem>
            <BreadcrumbLink asChild>
              <Link href={`/topics/${topic.id}`}>{topic.title}</Link>
            </BreadcrumbLink>
          </BreadcrumbItem>
          <BreadcrumbSeparator />
          {video.short?.parent ? (
            <>
              <BreadcrumbItem>
                <BreadcrumbLink asChild>
                  <Link href={videoHref(topic.id, video.short.parent.id, stage)}>
                    Ep {video.short.parent.episode}
                  </Link>
                </BreadcrumbLink>
              </BreadcrumbItem>
              <BreadcrumbSeparator />
              <BreadcrumbItem>
                <BreadcrumbPage>Short {video.episode}</BreadcrumbPage>
              </BreadcrumbItem>
            </>
          ) : video.short ? (
            <BreadcrumbItem>
              <BreadcrumbPage>Short {video.episode}</BreadcrumbPage>
            </BreadcrumbItem>
          ) : (
            <BreadcrumbItem>
              <BreadcrumbPage>Ep {video.episode}</BreadcrumbPage>
            </BreadcrumbItem>
          )}
        </BreadcrumbList>
      </Breadcrumb>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-[26px] font-semibold tracking-tight">{videoTitle(topic, video)}</h1>
            {video.short && (
              <Badge variant="outline" className="text-zinc-700">
                {video.short.parent ? `Short · 9:16 · from Ep ${video.short.parent.episode}` : "Short · 9:16"}
              </Badge>
            )}
          </div>
          <p className="mt-1 text-muted-foreground">{summary}</p>
          {video.shorts && video.shorts.length > 0 && (
            <ShortLinks topicId={topic.id} stage={stage} shorts={video.shorts} />
          )}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
      <nav aria-label="Video stages" className="flex flex-wrap gap-x-6 border-b">
        {STAGES.map((tab) => {
          const isCurrent = tab.key === stage;
          return (
            <Link
              key={tab.key}
              href={videoHref(topic.id, video.id, tab.key)}
              aria-current={isCurrent ? "page" : undefined}
              className={cn(
                "-mb-px inline-flex h-10 items-center gap-2 border-b-2 px-1 font-medium",
                isCurrent
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              )}
            >
              <StatusDot status={video.stages[tab.key]} decorative />
              {tab.tab}
              <span className="sr-only">({statusLabel(video.stages[tab.key])})</span>
            </Link>
          );
        })}
      </nav>
    </header>
  );
}

/** A long video's shorts, one link each, to the same stage of the short. */
function ShortLinks({
  topicId,
  stage,
  shorts,
}: {
  topicId: string;
  stage: Stage;
  shorts: NonNullable<HeaderVideo["shorts"]>;
}) {
  return (
    <p className="mt-1 text-[13px] text-muted-foreground">
      {shorts.length === 1 ? "1 short" : `${shorts.length} shorts`} (9:16):{" "}
      {shorts.map((short, index) => (
        <span key={short.id}>
          {index > 0 && " · "}
          <Link
            href={videoHref(topicId, short.id, stage)}
            className="text-foreground underline-offset-4 hover:underline"
          >
            {short.title}
          </Link>
        </span>
      ))}
    </p>
  );
}
