"use client";

import { cn } from "cn";
import { useRef, useState } from "react";

import {
  CriticLog,
  LiveCriticLog,
  renderCritic,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/critic-log";
import { LogoCard } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/logo-card";
import { RenderSettingsForm } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-settings-form";
import {
  SceneWriting,
  VISUAL_STATUS,
  writerLabel,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/scene-writing";
import { StatusDot } from "@/components/status";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { JobDetail, RenderScene, RenderView } from "@/lib/api";
import { formatTimestamp, sceneNumber } from "@/lib/format";

/** The player and stills' shape: a short is 9:16, shown no wider than a phone. */
export function frameClass(isVertical: boolean): string {
  return isVertical ? "mx-auto aspect-[9/16] w-full max-w-sm" : "aspect-video w-full";
}

/**
 * A video's render: the latest MP4 (or the selected scene's still, before the first render), the
 * scene timeline and word timings, the selected scene as written (with a note to rewrite it),
 * then the render settings, the logo and the critic log, live while a render job runs.
 */
export function LiveRenderPanel({
  view,
  renderJob,
  isVertical,
}: {
  view: RenderView;
  renderJob: JobDetail | null;
  isVertical: boolean;
}) {
  const player = useRef<HTMLVideoElement>(null);
  const [selectedId, setSelectedId] = useState(view.scenes[0]?.scene_id);
  const [time, setTime] = useState(0);
  const selected = view.scenes.find((scene) => scene.scene_id === selectedId) ?? view.scenes[0];
  const render = view.render;
  const videoUrl = render?.status === "done" ? render.video_url : null;
  const isBusy = view.status === "running";

  function select(scene: RenderScene) {
    setSelectedId(scene.scene_id);
    if (player.current && scene.start !== null) player.current.currentTime = scene.start;
  }

  function follow(seconds: number) {
    setTime(seconds);
    const playing = view.scenes.findLast((scene) => scene.start !== null && scene.start <= seconds);
    if (playing && player.current && !player.current.paused) setSelectedId(playing.scene_id);
  }

  if (!selected) return null;
  return (
    <div className="flex flex-wrap items-start gap-5">
      <Card className="min-w-0 flex-[3_1_32rem]">
        <CardContent className="gap-4">
          {render && !render.current && render.status === "done" && (
            <p className="rounded-md bg-amber-50 px-3 py-2 text-[13px] text-amber-900">
              Scenes, clips, the logo or settings changed since this render. Render again to update it.
            </p>
          )}
          {videoUrl ? (
            // Captions are burned into the video, from the word timings.
            <video
              ref={player}
              src={videoUrl}
              controls
              preload="metadata"
              onTimeUpdate={(event) => follow(event.currentTarget.currentTime)}
              className={cn(frameClass(isVertical), "rounded-md bg-zinc-950")}
            />
          ) : (
            <ScenePreview scene={selected} isVertical={isVertical} />
          )}

          <section aria-labelledby="timeline-heading" className="flex flex-col gap-2">
            <div className="flex flex-wrap justify-between gap-2">
              <h2 id="timeline-heading" className="font-semibold">
                Timeline
              </h2>
              <span className="text-[13px] text-muted-foreground">
                Scene widths follow narration length
              </span>
            </div>
            <ol className="flex gap-1 overflow-x-auto pb-1">
              {view.scenes.map((scene) => {
                const isSelected = scene.scene_id === selected.scene_id;
                const visual = VISUAL_STATUS[scene.visual_state];
                return (
                  <li
                    key={scene.scene_id}
                    className="min-w-10"
                    style={{ flex: `${scene.duration ?? Math.max(scene.words.length, 1)} 1 0` }}
                  >
                    <button
                      type="button"
                      aria-pressed={isSelected}
                      aria-label={`Scene ${scene.position}: ${scene.title}, ${visual.label}`}
                      onClick={() => select(scene)}
                      className={cn(
                        "w-full rounded px-1.5 py-2 text-left",
                        isSelected ? "bg-primary text-primary-foreground" : "bg-muted hover:bg-zinc-200"
                      )}
                    >
                      <span className="flex items-center gap-1.5 font-mono text-[11px]">
                        <StatusDot status={visual.status} />
                        {sceneNumber(scene.position)}
                      </span>
                      <span className="block truncate text-xs font-medium">{scene.title}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
            <WordTimings scene={selected} time={videoUrl ? time : null} />
          </section>

          <SceneWriting
            key={`${selected.scene_id}:${selected.visual_state}:${selected.note}`}
            videoId={view.video_id}
            scene={selected}
            isBusy={isBusy}
            isVertical={isVertical}
          />
        </CardContent>
      </Card>

      <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
        <RenderSettingsForm
          videoId={view.video_id}
          settings={view.settings}
          isBusy={isBusy}
          isVertical={isVertical}
        />
        <LogoCard
          videoId={view.video_id}
          settings={view.settings}
          shown={view.logo}
          box={view.logo_box}
          logos={view.logos}
          isBusy={isBusy}
          isVertical={isVertical}
        />
        {renderJob ? (
          <LiveCriticLog key={renderJob.id} job={renderJob} />
        ) : render ? (
          <CriticLog render={renderCritic(render)} />
        ) : (
          <NoCritic />
        )}
      </div>
    </div>
  );
}

/** Before the first render: the selected scene's middle still, or its headline until written. */
function ScenePreview({ scene, isVertical }: { scene: RenderScene; isVertical: boolean }) {
  const still = scene.stills[Math.floor(scene.stills.length / 2)];
  const label = scene.writer ? writerLabel(scene.writer) : "Not written yet";
  if (still) {
    return (
      // Small JPEGs straight from the media store: nothing for next/image to do.
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={still}
        alt={`Scene ${scene.position} as written: ${scene.summary || scene.headline}`}
        className={cn(frameClass(isVertical), "rounded-md bg-zinc-950 object-cover")}
      />
    );
  }
  return (
    <div
      role="img"
      aria-label={`Scene ${scene.position}: ${label}. ${scene.headline}`}
      className={cn(
        frameClass(isVertical),
        "flex flex-col justify-end gap-3 rounded-md bg-zinc-950 p-6 text-zinc-50 sm:p-8"
      )}
    >
      <span className="font-mono text-[13px] text-zinc-300">
        {scene.section} · Scene {sceneNumber(scene.position)} · {label}
      </span>
      <p className="text-lg font-semibold sm:text-2xl">{scene.headline || scene.title}</p>
    </div>
  );
}

/** Each word of the scene and when it is said in the video; the one being said is marked. */
function WordTimings({ scene, time }: { scene: RenderScene; time: number | null }) {
  const voiceStart = scene.voice_start;
  if (voiceStart === null || scene.words.length === 0) {
    return <p className="text-[13px] text-muted-foreground">Word timings show once the scene has a clip.</p>;
  }
  return (
    <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={`Word timings, scene ${scene.position}`}>
      {scene.words.map((word) => {
        const start = voiceStart + word.start;
        const isSaid = time !== null && time >= start && time < voiceStart + word.end;
        return (
          <li
            key={word.index}
            aria-current={isSaid ? "true" : undefined}
            className={cn(
              "rounded px-2 py-1 font-mono text-xs",
              isSaid ? "bg-primary text-primary-foreground" : "bg-muted"
            )}
          >
            {word.word}{" "}
            <span className={isSaid ? "text-zinc-300" : "text-zinc-600"}>
              {formatTimestamp(start)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function NoCritic() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Render critic</h2>
        </CardTitle>
        <CardDescription>
          Every render is checked: layout, type size and contrast before it renders, then its
          length, picture, sound and first frame. A scene that fails goes back to its writer with
          what was wrong, and the render tries again, up to 3 tries.
        </CardDescription>
      </CardHeader>
    </Card>
  );
}

