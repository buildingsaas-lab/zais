"use client";

import { cn } from "cn";
import { Play } from "lucide-react";
import { useId, useState } from "react";

import { StatusBadge, StatusDot } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { JobDetail } from "@/lib/api";
import { formatClock, formatTimestamp, sceneNumber } from "@/lib/format";
import { useJobEvents } from "@/lib/job-events";
import { VISUALS } from "@/lib/mock";
import { FRAME_RATES, RENDER_ENGINES, RESOLUTIONS, type TimelineScene } from "@/lib/mock-media";
import { criticFromEvents, type RenderCritic } from "@/lib/render-critic";

/**
 * Preview, scene timeline and word timings, plus render settings and the critic log.
 * The preview is a placeholder frame; clicking a scene moves the playhead to it. With a render
 * `job`, the critic log follows that job live; otherwise it shows the mock `render`.
 */
export function RenderPanel({
  timeline,
  render,
  job,
}: {
  timeline: TimelineScene[];
  render: RenderCritic;
  job?: JobDetail;
}) {
  const [selectedId, setSelectedId] = useState(
    timeline.find((entry) => entry.scene.position === render.scenePosition)?.scene.id ??
      timeline[0].scene.id
  );
  const selected = timeline.find((entry) => entry.scene.id === selectedId) ?? timeline[0];
  const last = timeline[timeline.length - 1];
  const total = last.start + (last.clip?.duration ?? 0);
  const visual = VISUALS.find((option) => option.key === selected.scene.visual)?.label;

  return (
    <div className="flex flex-wrap items-start gap-5">
      <Card className="min-w-0 flex-[3_1_32rem]">
        <CardContent className="gap-4">
          <div
            role="img"
            aria-label={`Preview of scene ${selected.scene.position}: ${selected.scene.title}`}
            className="flex aspect-video flex-col justify-end gap-3.5 rounded-md bg-zinc-950 p-6 text-zinc-50 sm:p-8"
          >
            <span className="font-mono text-[13px] text-zinc-400">
              Scene {sceneNumber(selected.scene.position)} · {visual}
            </span>
            <p className="text-center text-lg font-medium sm:text-xl">
              <Caption narration={selected.scene.narration} highlight={selected.scene.highlightWord} />
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="outline" size="icon" aria-label="Play">
              <Play className="fill-current" />
            </Button>
            <span className="font-mono text-[13px] text-muted-foreground">
              {formatClock(selected.start)} / {formatClock(total)}
            </span>
            <Progress
              value={total ? Math.round((selected.start / total) * 100) : 0}
              aria-label="Playhead"
              className="h-1 flex-1"
            />
          </div>
          <section aria-labelledby="timeline-heading" className="flex flex-col gap-2">
            <div className="flex justify-between">
              <h2 id="timeline-heading" className="font-semibold">
                Timeline
              </h2>
              <span className="text-[13px] text-muted-foreground">
                Scene widths follow narration length
              </span>
            </div>
            <ol className="flex gap-1">
              {timeline.map(({ scene, clip }) => {
                const isSelected = scene.id === selected.scene.id;
                return (
                  <li
                    key={scene.id}
                    className="min-w-10"
                    style={{ flex: `${clip?.duration ?? 1} 1 0` }}
                  >
                    <button
                      type="button"
                      aria-pressed={isSelected}
                      onClick={() => setSelectedId(scene.id)}
                      className={cn(
                        "w-full rounded px-1.5 py-2 text-left",
                        isSelected ? "bg-primary text-primary-foreground" : "bg-muted hover:bg-zinc-200"
                      )}
                    >
                      <span className="block font-mono text-[11px]">
                        {sceneNumber(scene.position)}
                      </span>
                      <span className="block truncate text-xs font-medium">{scene.title}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
            {selected.clip && (
              <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Word timings">
                {selected.clip.words.map((word) => {
                  const isHighlight = word.word.toLowerCase().startsWith(selected.scene.highlightWord.toLowerCase());
                  return (
                    <li
                      key={word.index}
                      className={cn(
                        "rounded px-2 py-1 font-mono text-xs",
                        isHighlight ? "bg-primary text-primary-foreground" : "bg-muted"
                      )}
                    >
                      {word.word}{" "}
                      <span className={isHighlight ? "text-zinc-300" : "text-zinc-600"}>
                        {formatTimestamp(selected.start + word.start)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </CardContent>
      </Card>

      <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
        <RenderSettings />
        {job ? <LiveCriticLog key={job.id} job={job} /> : <CriticLog render={render} />}
      </div>
    </div>
  );
}

/** The narration with the highlight word underlined, as the caption shows it. */
function Caption({ narration, highlight }: { narration: string; highlight: string }) {
  const index = narration.toLowerCase().indexOf(highlight.toLowerCase());
  if (index < 0) return <>{narration}</>;
  return (
    <>
      {narration.slice(0, index)}
      <span className="underline underline-offset-4">{narration.slice(index, index + highlight.length)}</span>
      {narration.slice(index + highlight.length)}
    </>
  );
}

function SettingSelect({
  label,
  options,
}: {
  label: string;
  options: readonly string[];
}) {
  const id = useId();
  const [value, setValue] = useState(options[0]);
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={setValue}>
        <SelectTrigger id={id} className="w-full">
          <SelectValue>{value}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option} value={option}>
              {option}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function RenderSettings() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Render settings</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="gap-3">
        <SettingSelect label="Engine" options={RENDER_ENGINES} />
        <div className="grid grid-cols-2 gap-3">
          <SettingSelect label="Resolution" options={RESOLUTIONS} />
          <SettingSelect label="Frame rate" options={FRAME_RATES} />
        </div>
        <CardDescription className="text-xs">
          Voiceover: Kokoro · af_heart (draft). Switch to your clone on the Voiceover tab.
        </CardDescription>
      </CardContent>
    </Card>
  );
}

function criticBadge(render: RenderCritic): string {
  const tries = `try ${render.attempt} of ${render.maxAttempts}`;
  if (render.status === "not_started") return "Queued";
  if (render.status === "done") return `Passed on ${tries}`;
  if (render.status === "failed") return `Stopped on ${tries}`;
  return render.scenePosition ? `Scene ${sceneNumber(render.scenePosition)} · ${tries}` : tries;
}

function LiveCriticLog({ job }: { job: JobDetail }) {
  return <CriticLog render={criticFromEvents(useJobEvents(job))} />;
}

function CriticLog({ render }: { render: RenderCritic }) {
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle className="text-base font-semibold">
          <h2>Render critic</h2>
        </CardTitle>
        <StatusBadge status={render.status}>{criticBadge(render)}</StatusBadge>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col gap-3">
          {render.log.map((entry, index) => (
            <li key={`${index}-${entry.title}`} className="flex items-start gap-2.5">
              <StatusDot status={entry.status} className="mt-1.5" />
              <div>
                <p className="font-medium">{entry.title}</p>
                <p className="text-[13px] leading-normal text-muted-foreground">{entry.detail}</p>
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
