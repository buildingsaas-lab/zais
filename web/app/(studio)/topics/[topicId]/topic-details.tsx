import { Plus, RotateCw } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { VideoRow } from "@/app/(studio)/topics/[topicId]/video-row";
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
import { Progress } from "@/components/ui/progress";
import { getTopic, type MockTopic } from "@/lib/mock";

function topicSummary(topic: MockTopic): string {
  const count = topic.videos.length;
  const format = topic.format === "series" ? `Series · ${count} videos` : "Single video";
  return `${format} · ${topic.audience.toLowerCase()} · one research pack shared by every video`;
}

/** Reads the topic id from the URL, so it renders inside the page's Suspense boundary. */
export async function TopicDetails({ params }: Pick<PageProps<"/topics/[topicId]">, "params">) {
  const { topicId } = await params;
  const topic = getTopic(topicId);
  if (!topic) notFound();

  return (
    <>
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
              <BreadcrumbPage>{topic.title}</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-semibold tracking-tight">{topic.title}</h1>
            <p className="mt-1 text-muted-foreground">{topicSummary(topic)}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline">
              <RotateCw />
              Re-run research
            </Button>
            <Button>
              <Plus />
              Add video
            </Button>
          </div>
        </div>
      </header>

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
          <ResearchPackCard topic={topic} />
          <DecisionCard topic={topic} />
        </div>
      </div>
    </>
  );
}

function ResearchPackCard({ topic }: { topic: MockTopic }) {
  const { facts, sources, flagged } = topic.research;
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
        <Button variant="outline" size="sm">
          Open research
        </Button>
      </CardContent>
    </Card>
  );
}

function DecisionCard({ topic }: { topic: MockTopic }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{topic.format === "series" ? "Why a series" : "Why a single video"}</h2>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="flex flex-col gap-3">
          {topic.signals.map((signal) => (
            <li key={signal.name} className="flex flex-col gap-1.5">
              <div className="flex justify-between text-[13px]">
                <span className="font-medium">{signal.name}</span>
                <span className="text-muted-foreground">{signal.value}</span>
              </div>
              <Progress
                value={Math.round(signal.score * 100)}
                aria-label={`${signal.name}: ${signal.value}`}
              />
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
