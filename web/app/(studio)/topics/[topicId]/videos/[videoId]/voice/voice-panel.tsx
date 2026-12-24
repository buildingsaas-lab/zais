"use client";

import { cn } from "cn";
import { useId, useState } from "react";

import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { countWords, formatClock, formatTimestamp, sceneNumber } from "@/lib/format";
import { type MockClip, type TimelineScene, VOICES, type VoiceSettings } from "@/lib/mock-media";

const SPEEDS = [
  { value: "0.9", label: "0.9× tutorial" },
  { value: "1", label: "1.0×" },
  { value: "1.1", label: "1.1×" },
];
const SCENE_GAPS = [
  { value: "250", label: "250 ms" },
  { value: "400", label: "400 ms" },
  { value: "700", label: "700 ms" },
];

function ClipStatus({ clip }: { clip: MockClip | null }) {
  if (!clip) return <StatusBadge status="not_started">Not made</StatusBadge>;
  if (clip.stale) return <StatusBadge status="needs_you">Script changed</StatusBadge>;
  if (clip.status === "done") return <StatusBadge status="done">Ready</StatusBadge>;
  return <StatusBadge status={clip.status} />;
}

/**
 * Clip per scene, the selected scene's word timings, and the voice settings.
 * Mock for M2: "Play" selects the scene (no audio yet); settings stay in the page.
 */
export function VoicePanel({ timeline }: { timeline: TimelineScene[] }) {
  const [selectedId, setSelectedId] = useState(timeline[0].scene.id);
  const selected = timeline.find((entry) => entry.scene.id === selectedId) ?? timeline[0];

  return (
    <div className="flex flex-wrap items-start gap-5">
      <Card className="min-w-0 flex-[2_1_32rem] gap-0 py-0">
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 py-4">
          <CardTitle className="text-base font-semibold">
            <h2>Voiceover by scene</h2>
          </CardTitle>
          <span className="text-[13px] text-muted-foreground">
            Edit a scene&apos;s script and only that clip regenerates
          </span>
        </CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[35rem] border-collapse">
            <thead>
              <tr className="text-left text-[13px] text-muted-foreground">
                <th className="px-5 py-2.5 font-medium">Scene</th>
                <th className="px-2.5 py-2.5 font-medium">Length</th>
                <th className="px-2.5 py-2.5 font-medium">Words</th>
                <th className="px-2.5 py-2.5 font-medium">Status</th>
                <th className="px-5 py-2.5 text-right font-medium">Audio</th>
              </tr>
            </thead>
            <tbody>
              {timeline.map(({ scene, clip }) => {
                const number = sceneNumber(scene.position);
                const isSelected = scene.id === selected.scene.id;
                return (
                  <tr key={scene.id} className={cn("border-t", isSelected && "bg-zinc-50")}>
                    <td className="px-5 py-3">
                      <span className="font-mono text-xs text-muted-foreground">{number}</span>{" "}
                      <span className="font-medium">{scene.title}</span>
                    </td>
                    <td className="px-2.5 py-3 font-mono text-[13px]">
                      {clip ? formatClock(clip.duration) : "—"}
                    </td>
                    <td className="px-2.5 py-3 text-muted-foreground">
                      {countWords(scene.narration)}
                    </td>
                    <td className="px-2.5 py-3">
                      <ClipStatus clip={clip} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={!clip}
                        aria-label={`Play scene ${number}`}
                        aria-pressed={isSelected}
                        onClick={() => setSelectedId(scene.id)}
                      >
                        Play
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="border-t px-5 py-4">
          <h3 className="mb-2.5 font-semibold">
            Scene {sceneNumber(selected.scene.position)} · word timings
          </h3>
          {selected.clip ? (
            <ul className="flex flex-wrap gap-1.5">
              {selected.clip.words.map((word) => (
                <li key={word.index} className="rounded bg-muted px-2 py-1 font-mono text-xs">
                  {word.word}{" "}
                  <span className="text-zinc-600">{formatTimestamp(selected.start + word.start)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[13px] text-muted-foreground">No clip for this scene yet.</p>
          )}
        </div>
      </Card>
      <VoiceSettingsCard />
    </div>
  );
}

function VoiceSettingsCard() {
  const ids = { speed: useId(), gap: useId(), voice: useId() };
  const [settings, setSettings] = useState<VoiceSettings>({
    provider: "kokoro",
    speed: 1,
    sceneGapMs: 400,
  });

  return (
    <Card className="min-w-0 flex-[1_1_18rem]">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2 id={ids.voice}>Voice</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="gap-3">
        <div role="radiogroup" aria-labelledby={ids.voice} className="flex flex-col gap-3">
          {VOICES.map((voice) => {
            const isChosen = settings.provider === voice.provider;
            return (
              <button
                key={voice.provider}
                type="button"
                role="radio"
                aria-checked={isChosen}
                onClick={() => setSettings({ ...settings, provider: voice.provider })}
                className={cn(
                  "flex flex-col gap-1 rounded-lg border bg-card p-3.5 text-left",
                  isChosen && "border-primary ring-1 ring-primary"
                )}
              >
                <span className="flex justify-between gap-2">
                  <span className="font-semibold">{voice.name}</span>
                  <Badge variant="outline" className="text-zinc-700">
                    {voice.tag}
                  </Badge>
                </span>
                <span className="text-[13px] text-muted-foreground">{voice.description}</span>
              </button>
            );
          })}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={ids.speed}>Speed</Label>
            <Select
              value={String(settings.speed)}
              onValueChange={(value) => setSettings({ ...settings, speed: Number(value) })}
            >
              <SelectTrigger id={ids.speed} className="w-full">
                <SelectValue>
                  {SPEEDS.find((speed) => speed.value === String(settings.speed))?.label}
                </SelectValue>
              </SelectTrigger>
              <SelectContent>
                {SPEEDS.map((speed) => (
                  <SelectItem key={speed.value} value={speed.value}>
                    {speed.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={ids.gap}>Scene gap</Label>
            <Select
              value={String(settings.sceneGapMs)}
              onValueChange={(value) => setSettings({ ...settings, sceneGapMs: Number(value) })}
            >
              <SelectTrigger id={ids.gap} className="w-full">
                <SelectValue>{`${settings.sceneGapMs} ms`}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {SCENE_GAPS.map((gap) => (
                  <SelectItem key={gap.value} value={gap.value}>
                    {gap.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
        <CardDescription className="text-xs">
          Same TTSProvider interface, so switching voices never touches the timeline.
        </CardDescription>
      </CardContent>
    </Card>
  );
}
