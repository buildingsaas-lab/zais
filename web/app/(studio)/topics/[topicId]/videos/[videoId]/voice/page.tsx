import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Unavailable } from "@/app/(studio)/unavailable";
import {
  loadVideo,
  type VideoPage,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/load-video";
import { StageEmpty } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/stage-empty";
import {
  VideoHeader,
  videoSummary,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-header";
import { VideoSkeleton } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/video-skeleton";
import { MakeVoiceover } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/voice/voice-actions";
import {
  type PanelScene,
  VoicePanel,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/voice/voice-panel";
import { VoiceProgress } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/voice/voice-progress";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  getJob,
  getScript,
  getVoiceover,
  type JobDetail,
  type Status,
  type VoiceoverView,
} from "@/lib/api";
import { countWords, formatClock, readingSeconds } from "@/lib/format";
import { scripts, videoParams } from "@/lib/mock";
import { sceneTimeline } from "@/lib/mock-media";
import { videoHref } from "@/lib/video-progress";

export const metadata: Metadata = { title: "Voiceover · Zais" };

export function generateStaticParams() {
  return videoParams();
}

export default function VoicePage({ params }: PageProps<"/topics/[topicId]/videos/[videoId]/voice">) {
  return (
    <Suspense fallback={<VideoSkeleton />}>
      <VoiceStage params={params} />
    </Suspense>
  );
}

async function VoiceStage({
  params,
}: Pick<PageProps<"/topics/[topicId]/videos/[videoId]/voice">, "params">) {
  const page = await loadVideo(params);
  return page.isSample ? <SampleVoice page={page} /> : <LiveVoice page={page} />;
}

/** A video from the API: clips made by the voiceover job, settings saved on the video. */
async function LiveVoice({ page }: { page: VideoPage }) {
  const { topic, video } = page;
  const loaded = await getVoiceover(video.id);
  if (loaded.error) return <Unavailable what="this voiceover" />;
  const view = loaded.data;
  const scenes = panelScenes(view);
  const hasClips = scenes.some((scene) => scene.clip);
  const isBusy = view.status === "running";
  const watched = await watchedJob(view, video.id, video.stages.script);

  const actions = view.script_approved ? (
    <>
      {hasClips && (
        <MakeVoiceover videoId={video.id} toMake={view.to_make} hasClips isBusy={isBusy} />
      )}
      <Button asChild>
        <Link href={videoHref(topic.id, video.id, "render")}>Continue to render</Link>
      </Button>
    </>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="voice"
        summary={liveSummary(view, scenes)}
        actions={actions}
      />
      {watched && (
        <VoiceProgress job={watched} {...(view.script_approved ? MAKING : FINISHING_SCRIPT)} />
      )}
      {!view.script_approved && !watched && (
        <StageEmpty
          title="No voiceover yet"
          description="Each scene gets its own clip with word timings once you approve the script."
          action={{ label: "Go to script", href: videoHref(topic.id, video.id, "script") }}
        />
      )}
      {view.script_approved && !hasClips && !isBusy && <NoClips view={view} />}
      {hasClips && <VoicePanel scenes={scenes} settings={view.settings} videoId={video.id} />}
    </>
  );
}

const MAKING = {
  title: "Making the voiceover",
  description:
    "Kokoro speaks each changed scene, then Whisper listens to time every word. Unchanged scenes are kept. You can leave this page.",
};
const FINISHING_SCRIPT = {
  title: "Finishing the script",
  description: "Saving the approved script. The voiceover starts right after.",
};

/** The job to follow live: the voiceover being made, or the script job finishing an approval. */
async function watchedJob(
  view: VoiceoverView,
  videoId: string,
  scriptStage: Status
): Promise<JobDetail | null> {
  if (view.status === "running" && view.job) return (await getJob(view.job.id)).data ?? null;
  if (view.script_approved || scriptStage !== "running") return null;
  const script = await getScript(videoId);
  const job = script.data?.job;
  return job ? ((await getJob(job.id)).data ?? null) : null;
}

/** Approved, but no clip yet: the first voiceover, or one that failed before making any. */
function NoClips({ view }: { view: VoiceoverView }) {
  const failed = view.status === "failed" ? view.job?.error : null;
  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{failed ? "Making the voiceover failed" : "No voiceover yet"}</h2>
        </CardTitle>
        <CardDescription>
          {failed ??
            "Kokoro speaks each scene on this machine, and Whisper times every word for captions and cues."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="self-start">
          <MakeVoiceover
            videoId={view.video_id}
            toMake={view.to_make}
            hasClips={false}
            isBusy={false}
            label={failed ? "Try again" : "Make voiceover"}
          />
        </div>
      </CardContent>
    </Card>
  );
}

/** Each scene with its clip, and where it starts in the video (clips plus the scene gaps). */
function panelScenes(view: VoiceoverView): PanelScene[] {
  const gap = view.settings.scene_gap_ms / 1000;
  let start = 0;
  return view.scenes.map((scene) => {
    const clip = scene.clip;
    const entry: PanelScene = {
      id: scene.scene_id,
      position: scene.position,
      title: scene.title,
      wordCount: scene.word_count,
      start,
      clip: clip && {
        status: clip.status,
        stale: clip.stale,
        duration: clip.duration,
        audioUrl: clip.audio_url,
        words: clip.words.map((word) => ({ ...word, heard: word.source === "heard" })),
        problem: clip.problem,
      },
    };
    start += (clip?.duration ?? readingSeconds(scene.word_count)) + gap;
    return entry;
  });
}

function liveSummary(view: VoiceoverView, scenes: PanelScene[]): string {
  const { voice, speed } = view.settings;
  const narration = scenes.reduce((total, scene) => total + (scene.clip?.duration ?? 0), 0);
  const length = narration > 0 ? `${formatClock(narration)} of narration` : "no clips yet";
  return `${scenes.length} scenes · ${length} · Kokoro ${voice} at ${speed.toFixed(1)}×`;
}

/** A sample video from the mock data: "Play" selects a scene (there's no audio). */
function SampleVoice({ page }: { page: VideoPage }) {
  const { topic, video } = page;
  const scenes: PanelScene[] = sceneTimeline(video.id).map(({ scene, clip, start }) => ({
    id: scene.id,
    position: scene.position,
    title: scene.title,
    wordCount: countWords(scene.narration),
    start,
    clip: clip && {
      status: clip.status,
      stale: clip.stale ? "script_changed" : null,
      duration: clip.duration,
      audioUrl: null,
      words: clip.words.map((word) => ({ ...word, heard: true })),
      problem: null,
    },
  }));
  const hasClips = scenes.some((scene) => scene.clip);
  const staleCount = scenes.filter((scene) => scene.clip?.stale).length;

  const actions = hasClips ? (
    <>
      <Button variant="outline" disabled={staleCount === 0}>
        Regenerate changed{staleCount > 0 && ` (${staleCount})`}
      </Button>
      <Button asChild>
        <Link href={videoHref(topic.id, video.id, "render")}>Continue to render</Link>
      </Button>
    </>
  ) : null;

  return (
    <>
      <VideoHeader
        topic={topic}
        video={video}
        stage="voice"
        summary={videoSummary(scripts[video.id] ?? [])}
        actions={actions}
      />
      {hasClips ? (
        <VoicePanel
          scenes={scenes}
          settings={{ provider: "kokoro", voice: "af_heart", speed: 1, scene_gap_ms: 400 }}
        />
      ) : (
        <StageEmpty
          title="No voiceover yet"
          description="Each scene gets its own clip with word timings once you approve the script."
          action={{ label: "Go to script", href: videoHref(topic.id, video.id, "script") }}
        />
      )}
    </>
  );
}
