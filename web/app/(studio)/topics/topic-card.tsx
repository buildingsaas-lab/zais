import Link from "next/link";

import { StatusDot } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import type { MockTopic } from "@/lib/mock";
import { videoProgress } from "@/lib/video-progress";

export function topicFormatLabel(topic: MockTopic): string {
  return topic.format === "series" ? `Series · ${topic.videos.length}` : "Single";
}

export function TopicCard({ topic }: { topic: MockTopic }) {
  return (
    <Link
      href={`/topics/${topic.id}`}
      className="group rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <Card className="h-full transition-shadow group-hover:shadow-md">
        <CardHeader className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="text-base font-semibold">{topic.title}</h3>
            <p className="mt-0.5 text-[13px] text-muted-foreground">{topic.updatedLabel}</p>
          </div>
          <Badge variant="outline" className="text-zinc-700">
            {topicFormatLabel(topic)}
          </Badge>
        </CardHeader>
        <CardContent>
          <ul className="flex flex-col gap-2 border-t pt-3">
            {topic.videos.map((video) => {
              const progress = videoProgress(video);
              return (
                <li key={video.id} className="flex items-center gap-2.5 text-[13px]">
                  <StatusDot status={progress.status} decorative />
                  <span className="min-w-0 flex-1 truncate font-medium">
                    {topic.format === "series" ? `Ep ${video.episode} · ` : ""}
                    {video.title}
                  </span>
                  <span className="text-muted-foreground">{progress.label}</span>
                </li>
              );
            })}
          </ul>
        </CardContent>
      </Card>
    </Link>
  );
}
