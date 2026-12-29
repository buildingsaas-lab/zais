import Link from "next/link";

import { StatusDot } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import type { Status, TopicSummary } from "@/lib/api";
import type { MockTopic } from "@/lib/mock";
import { videoProgress } from "@/lib/video-progress";

/** What a topic card shows, from a sample topic or one saved through the API. */
export type TopicCardData = {
  id: string;
  title: string;
  subtitle: string;
  badge: string;
  videos: { id: string; label: string; status: Status; progress: string }[];
  /** Shown in place of the video list while there are no videos. */
  emptyNote: string;
};

const createdDate = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });

export function sampleCard(topic: MockTopic): TopicCardData {
  const isSeries = topic.format === "series";
  return {
    id: topic.id,
    title: topic.title,
    subtitle: topic.updatedLabel,
    badge: isSeries ? `Series · ${topic.videos.length}` : "Single",
    videos: topic.videos.map((video) => {
      const progress = videoProgress(video);
      return {
        id: video.id,
        label: isSeries ? `Ep ${video.episode} · ${video.title}` : video.title,
        status: progress.status,
        progress: progress.label,
      };
    }),
    emptyNote: "No videos yet",
  };
}

export function savedCard(topic: TopicSummary): TopicCardData {
  const badge = { series: "Series", single: "Single", shorts: "Shorts only" } as const;
  return {
    id: topic.id,
    title: topic.title,
    subtitle: `Created ${createdDate.format(new Date(topic.created_at))}`,
    badge: topic.format ? badge[topic.format] : "Analyzing",
    videos: [],
    emptyNote: emptyNote(topic),
  };
}

function emptyNote(topic: TopicSummary): string {
  if (topic.format === "shorts") return `Analyzed · ${topic.video_count} shorts planned`;
  if (topic.format) return "Analyzed · videos arrive with the episode plan";
  return topic.shorts_only ? "Researching for shorts" : "Deciding single video or series";
}

export function TopicCard({ topic }: { topic: TopicCardData }) {
  return (
    <Link
      href={`/topics/${topic.id}`}
      className="group rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <Card className="h-full transition-shadow group-hover:shadow-md">
        <CardHeader className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="text-base font-semibold">{topic.title}</h3>
            <p className="mt-0.5 text-[13px] text-muted-foreground">{topic.subtitle}</p>
          </div>
          <Badge variant="outline" className="text-zinc-700">
            {topic.badge}
          </Badge>
        </CardHeader>
        <CardContent>
          {topic.videos.length > 0 ? (
            <ul className="flex flex-col gap-2 border-t pt-3">
              {topic.videos.map((video) => (
                <li key={video.id} className="flex items-center gap-2.5 text-[13px]">
                  <StatusDot status={video.status} decorative />
                  <span className="min-w-0 flex-1 truncate font-medium">{video.label}</span>
                  <span className="text-muted-foreground">{video.progress}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="border-t pt-3 text-[13px] text-muted-foreground">{topic.emptyNote}</p>
          )}
        </CardContent>
      </Card>
    </Link>
  );
}
