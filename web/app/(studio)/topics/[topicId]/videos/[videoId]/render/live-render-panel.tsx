"use client";

import { cn } from "cn";
import { useRef, useState } from "react";

import {
  CriticLog,
  LiveCriticLog,
  renderCritic,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/critic-log";
import { RenderSettingsForm } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-settings-form";
import {
  DESIGNS,
  ScenePlanEditor,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/scene-plan-editor";
import { StatusDot } from "@/components/status";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { JobDetail, RenderScene, RenderView, Status } from "@/lib/api";
import { formatTimestamp, sceneNumber } from "@/lib/format";

const PLAN_STATUS: Record<RenderScene["plan_state"], { status: Status; label: string }> = {
  ready: { status: "done", label: "plan ready" },
  stale: { status: "needs_you", label: "plan older than the narration" },
  missing: { status: "not_started", label: "no plan yet" },
};

/**
 * A video's render: the latest MP4 (or the selected scene's plan, before the first render), the
 * scene timeline and word timings, the selected scene's plan to review, then the render
 * settings and the critic log, live while a render job runs.
 */
export function LiveRenderPanel({
  view,
  renderJob,
}: {
  view: RenderView;
  renderJob: JobDetail | null;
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
              Scenes, clips or settings changed since this render. Render again to update it.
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
              className="aspect-video w-full rounded-md bg-zinc-950"
            />
          ) : (
            <PlanPreview scene={selected} />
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
                const plan = PLAN_STATUS[scene.plan_state];
                return (
                  <li
                    key={scene.scene_id}
                    className="min-w-10"
                    style={{ flex: `${scene.duration ?? Math.max(scene.words.length, 1)} 1 0` }}
                  >
                    <button
                      type="button"
                      aria-pressed={isSelected}
                      aria-label={`Scene ${scene.position}: ${scene.title}, ${plan.label}`}
                      onClick={() => select(scene)}
                      className={cn(
                        "w-full rounded px-1.5 py-2 text-left",
                        isSelected ? "bg-primary text-primary-foreground" : "bg-muted hover:bg-zinc-200"
                      )}
                    >
                      <span className="flex items-center gap-1.5 font-mono text-[11px]">
                        <StatusDot status={plan.status} />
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

          <ScenePlanEditor
            key={`${selected.scene_id}:${selected.plan_state}:${JSON.stringify(selected.plan)}`}
            videoId={view.video_id}
            scene={selected}
            isBusy={isBusy}
          />
        </CardContent>
      </Card>

      <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
        <RenderSettingsForm
          videoId={view.video_id}
          settings={view.settings}
          isBusy={isBusy}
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

/** Before the first render: what the selected scene will show, from its plan. */
function PlanPreview({ scene }: { scene: RenderScene }) {
  const design = scene.plan ? DESIGNS[scene.plan.design] : "Not planned yet";
  return (
    <div
      role="img"
      aria-label={`Scene ${scene.position}: ${design}. ${scene.headline}`}
      className="flex aspect-video flex-col justify-end gap-3 rounded-md bg-zinc-950 p-6 text-zinc-50 sm:p-8"
    >
      <span className="font-mono text-[13px] text-zinc-300">
        {scene.section} · Scene {sceneNumber(scene.position)} · {design}
      </span>
      <p className="text-lg font-semibold sm:text-2xl">{scene.headline || scene.title}</p>
      {scene.plan?.design === "points" && (
        <ul className="list-disc pl-5 text-sm text-zinc-300 sm:text-base">
          {scene.plan.points?.map((point) => <li key={point}>{point}</li>)}
        </ul>
      )}
      {scene.plan && ["code", "code_focus", "diff"].includes(scene.plan.design) && (
        <pre className="overflow-hidden font-mono text-xs leading-relaxed text-zinc-300 sm:text-sm">
          {scene.plan.code?.slice(0, 6).join("\n")}
        </pre>
      )}
      {scene.plan?.design === "flow" && (
        <p className="font-mono text-xs text-zinc-300 sm:text-sm">{scene.plan.nodes?.join(" → ")}</p>
      )}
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
          length, picture, sound and first frame. Text that doesn&apos;t fit is made smaller and
          tried again, up to 3 tries.
        </CardDescription>
      </CardHeader>
    </Card>
  );
}

