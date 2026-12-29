import { Plus, RotateCw } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { VideoRow } from "@/app/(studio)/topics/[topicId]/video-row";
import { Unavailable } from "@/app/(studio)/unavailable";
import { DecisionSignals } from "@/components/decision-signals";
import { StatusBadge } from "@/components/status";
import { StatTile } from "@/components/stat-tile";
import { Badge } from "@/components/ui/badge";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type DecisionSignal,
  getTopic,
  type Status,
  type TopicDetail,
  type TopicFormat,
  type VideoSummary,
} from "@/lib/api";
import { getTopic as getSampleTopic, type MockTopic, type Stage } from "@/lib/mock";
import { videoHref } from "@/lib/video-progress";

/**
 * Reads the topic id from the URL, so it renders inside the page's Suspense boundary.
 * Sample topics come from the mock data; every other topic comes from the API.
 */
export async function TopicDetails({ params }: Pick<PageProps<"/topics/[topicId]">, "params">) {
  const { topicId } = await params;
  const sample = getSampleTopic(topicId);
  if (sample) return <SampleTopic topic={sample} />;

  await connection();
  const topic = await getTopic(topicId);
  if (topic.error === "not_found") notFound();
  if (topic.error) return <Unavailable what="this topic" />;
  return <AnalyzedTopic topic={topic.data} />;
}

function TopicHeader({
  title,
  summary,
  actions,
}: {
  title: string;
  summary: string;
  actions: React.ReactNode;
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
            <BreadcrumbPage>{title}</BreadcrumbPage>
          </BreadcrumbItem>
        </BreadcrumbList>
      </Breadcrumb>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight">{title}</h1>
          <p className="mt-1 text-muted-foreground">{summary}</p>
        </div>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
    </header>
  );
}

function formatLabel(format: TopicFormat, videos: number): string {
  if (format === "shorts") return `Shorts only · ${videos} shorts`;
  return format === "series" ? `Series · ${videos} videos` : "Single video";
}

/** "Series · 3 videos · intermediate devs · ~25 min each", or the same while it's analyzed. */
function topicSummary(topic: TopicDetail): string {
  const audience = topic.audience.toLowerCase();
  const { decision } = topic;
  if (topic.shorts_only) {
    const what = decision ? formatLabel("shorts", topic.videos.length) : "Being analyzed · shorts only";
    return `${what} · ${audience} · 9:16, under 1 min each`;
  }
  return decision
    ? `${formatLabel(decision.format, decision.videos)} · ${audience} · ~${topic.target_minutes} min each`
    : `Being analyzed · ${audience} · ~${topic.target_minutes} min videos`;
}

/** A topic from the API: its decision, research pack and planned videos, once analyzed. */
function AnalyzedTopic({ topic }: { topic: TopicDetail }) {
  const { decision } = topic;
  const summary = topicSummary(topic);
  const analysisHref = `/topics/${topic.id}/analyzing`;

  return (
    <>
      <TopicHeader
        title={topic.title}
        summary={summary}
        actions={
          <Button variant={decision ? "outline" : "default"} asChild>
            <Link href={analysisHref}>{decision ? "View analysis" : "Watch the analysis"}</Link>
          </Button>
        }
      />

      <div className="flex flex-wrap items-start gap-5">
        <Card className="min-w-0 flex-[2_1_32rem]">
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              <h2>{topic.shorts_only ? "Shorts" : "Videos"}</h2>
            </CardTitle>
          </CardHeader>
          <CardContent>
            {topic.videos.length ? (
              <ol className="flex flex-col divide-y">
                {topic.videos.map((video) => (
                  <PlannedVideo key={video.id} topicId={topic.id} video={video} />
                ))}
              </ol>
            ) : (
              <p className="text-[13px] text-muted-foreground">
                {topic.shorts_only
                  ? "No shorts yet. Research and the shorts plan add them, up to 3."
                  : "No videos yet. Research and the episode plan add them, one per planned video."}
              </p>
            )}
          </CardContent>
        </Card>

        <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
          {decision && (
            <ResearchPackCard
              {...topic.research}
              note={topic.fact_check_note}
              href={`/topics/${topic.id}/research`}
            />
          )}
          {topic.shorts_only ? null : decision ? (
            <DecisionCard
              format={decision.format}
              signals={decision.signals}
              reason={decision.reason}
            />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle className="text-base font-semibold">
                  <h2>Single video or series</h2>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-[13px] text-muted-foreground">
                  Decided once the analysis finishes.
                </p>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

/** A sample topic from the mock data, with videos, research and every stage filled in. */
function SampleTopic({ topic }: { topic: MockTopic }) {
  const summary = `${formatLabel(topic.format, topic.videos.length)} · ${topic.audience.toLowerCase()} · one research pack shared by every video`;
  return (
    <>
      <TopicHeader
        title={topic.title}
        summary={summary}
        actions={
          <>
            <Button variant="outline">
              <RotateCw />
              Re-run research
            </Button>
            <Button>
              <Plus />
              Add video
            </Button>
          </>
        }
      />

      <div className="flex flex-wrap items-start gap-5">
        <Card className="min-w-0 flex-[2_1_32rem] gap-0 pb-0">
          <CardHeader className="flex flex-wrap items-center justify-between gap-2 pb-4">
            <CardTitle className="text-base font-semibold">
              <h2>Videos</h2>
            </CardTitle>
            <span className="text-[13px] text-muted-foreground">
              Script → Voiceover → Render → Repurpose
            </span>
          </CardHeader>
          <ul>
            {topic.videos.map((video) => (
              <VideoRow key={video.id} topicId={topic.id} video={video} />
            ))}
          </ul>
        </Card>

        <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
          <ResearchPackCard {...topic.research} />
          <DecisionCard format={topic.format} signals={topic.signals} />
        </div>
      </div>
    </>
  );
}

const SCRIPT_STATUS: Record<VideoSummary["script_status"], string> = {
  not_started: "Script not started",
  running: "Writing script",
  needs_you: "Script needs your review",
  done: "Script approved",
  failed: "Script failed",
};

const VOICE_STATUS: Record<VideoSummary["voice_status"], string> = {
  not_started: "Voiceover not started",
  running: "Making voiceover",
  needs_you: "Voiceover needs you",
  done: "Voiceover ready",
  failed: "Voiceover failed",
};

const RENDER_STATUS: Record<VideoSummary["render_status"], string> = {
  not_started: "Render not started",
  running: "Rendering",
  needs_you: "Ready to render",
  done: "Video rendered",
  failed: "Render failed",
};

/** The stage a video is at, its page and its badge: the script, then (once approved) its
 * voiceover, then (once every clip is ready) its render. */
function currentStage(video: VideoSummary): { stage: Stage; status: Status; label: string } {
  if (video.script_status !== "done") {
    return { stage: "script", status: video.script_status, label: SCRIPT_STATUS[video.script_status] };
  }
  if (video.voice_status !== "done") {
    return { stage: "voice", status: video.voice_status, label: VOICE_STATUS[video.voice_status] };
  }
  return { stage: "render", status: video.render_status, label: RENDER_STATUS[video.render_status] };
}

/** A planned video: its title, what a viewer can do after watching, and where it is; then
 * its shorts, if it has any. */
function PlannedVideo({ topicId, video }: { topicId: string; video: VideoSummary }) {
  const { stage, status, label } = currentStage(video);
  const shorts = video.shorts ?? [];
  return (
    <li className="flex flex-col gap-2.5 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1.5">
        <div className="flex min-w-0 flex-[1_1_20rem] flex-col gap-1">
          <Link
            href={videoHref(topicId, video.id, stage)}
            className="font-medium underline-offset-4 hover:underline"
          >
            <span className="text-muted-foreground">{video.episode}.</span> {video.title}
          </Link>
          {video.plan && (
            <p className="text-[13px] text-muted-foreground">{video.plan.outcomes.join(" · ")}</p>
          )}
        </div>
        <StatusBadge status={status}>{label}</StatusBadge>
      </div>
      {shorts.length > 0 && (
        <ol aria-label={`Shorts from video ${video.episode}`} className="flex flex-col gap-2 border-l-2 pl-4">
          {shorts.map((short) => (
            <PlannedShort key={short.id} topicId={topicId} short={short} />
          ))}
        </ol>
      )}
    </li>
  );
}

/** One short of a planned video: 9:16, its title and where it is. */
function PlannedShort({ topicId, short }: { topicId: string; short: VideoSummary }) {
  const { stage, status, label } = currentStage(short);
  return (
    <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
      <div className="flex min-w-0 flex-[1_1_16rem] items-center gap-2">
        <Badge variant="outline" className="text-zinc-700">
          Short · 9:16
        </Badge>
        <Link
          href={videoHref(topicId, short.id, stage)}
          className="min-w-0 text-sm font-medium underline-offset-4 hover:underline"
        >
          {short.title}
        </Link>
      </div>
      <StatusBadge status={status}>{label}</StatusBadge>
    </li>
  );
}

function ResearchPackCard({
  facts,
  sources,
  flagged,
  note,
  href,
}: {
  facts: number;
  sources: number;
  flagged: number;
  note?: string | null;
  /** The research page; sample topics have none. */
  href?: string;
}) {
  return (
    <Card>
      <CardHeader className="flex items-center justify-between">
        <CardTitle className="text-base font-semibold">
          <h2>Research pack</h2>
        </CardTitle>
        <Badge variant="outline" className="text-zinc-700">
          Shared
        </Badge>
      </CardHeader>
      <CardContent className="gap-3">
        <dl className="grid grid-cols-3 gap-2">
          <StatTile label="Facts" value={facts} />
          <StatTile label="Sources" value={sources} />
          <StatTile label="Flagged" value={flagged} highlight={flagged > 0} />
        </dl>
        {note && <p className="text-[13px] text-muted-foreground">{note}</p>}
        {href && (
          <Button variant="outline" size="sm" asChild>
            <Link href={href}>Open research</Link>
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

function DecisionCard({
  format,
  signals,
  reason,
}: {
  format: TopicFormat;
  signals: DecisionSignal[];
  reason?: string;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{format === "series" ? "Why a series" : "Why a single video"}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="gap-3">
        {reason && <p className="text-[13px] text-muted-foreground">{reason}</p>}
        <DecisionSignals signals={signals} />
      </CardContent>
    </Card>
  );
}
