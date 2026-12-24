import Link from "next/link";

import { StatusBar, statusLabel } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { type MockVideo, STAGES } from "@/lib/mock";
import { videoHref, videoProgress } from "@/lib/video-progress";

/** One video of the topic: episode, title, where it is, its 4 stages, and what to do next. */
export function VideoRow({ topicId, video }: { topicId: string; video: MockVideo }) {
  const progress = videoProgress(video);
  return (
    <li className="flex flex-wrap items-center gap-4 border-t px-5 py-4">
      <div className="min-w-0 flex-[1_1_16rem]">
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-zinc-700">
            Ep {video.episode}
          </Badge>
          <h3 className="font-semibold">{video.title}</h3>
        </div>
        <p className="mt-1 text-[13px] text-muted-foreground">{progress.detail}</p>
      </div>
      <ol className="flex flex-[1_1_16rem] gap-1" aria-label="Stages">
        {STAGES.map((stage) => (
          <li key={stage.key} className="flex flex-1 flex-col gap-1.5">
            <StatusBar status={video.stages[stage.key]} />
            <span className="text-[11px] text-muted-foreground">
              {stage.label}
              <span className="sr-only">: {statusLabel(video.stages[stage.key])}</span>
            </span>
          </li>
        ))}
      </ol>
      <Button variant="outline" size="sm" asChild>
        <Link href={videoHref(topicId, video.id, progress.stage)}>
          {progress.action}
          <span className="sr-only">: Ep {video.episode}</span>
        </Link>
      </Button>
    </li>
  );
}
