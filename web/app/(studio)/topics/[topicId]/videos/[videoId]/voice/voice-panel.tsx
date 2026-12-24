"use client";

import { cn } from "cn";
import { useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";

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
import type { Status } from "@/lib/api";
import { formatClock, formatTimestamp, sceneNumber } from "@/lib/format";
import { useVoiceCommands } from "@/lib/voice-commands";

/** One word of a clip, in seconds from the start of the clip. */
export type PanelWord = { index: number; word: string; start: number; end: number; heard: boolean };

export type PanelClip = {
  status: Status;
  /** Why the clip no longer matches its scene: only stale clips are made again. */
  stale: "script_changed" | "voice_changed" | null;
  duration: number | null;
  audioUrl: string | null;
  words: PanelWord[];
  /** Why it failed, or what to listen for. */
  problem: string | null;
};

export type PanelScene = {
  id: string;
  position: number;
  title: string;
  wordCount: number;
  clip: PanelClip | null;
  /** Where the scene starts in the finished video, in seconds. */
  start: number;
};

export type PanelSettings = {
  provider: "kokoro" | "qwen_clone";
  voice: string;
  speed: number;
  scene_gap_ms: number;
};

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

function ClipStatus({ clip }: { clip: PanelClip | null }) {
  if (!clip) return <StatusBadge status="not_started">Not made</StatusBadge>;
  if (clip.status === "failed") return <StatusBadge status="failed">Failed</StatusBadge>;
  if (clip.stale === "script_changed") return <StatusBadge status="needs_you">Script changed</StatusBadge>;
  if (clip.stale === "voice_changed") return <StatusBadge status="needs_you">Voice changed</StatusBadge>;
  if (clip.status === "needs_you") return <StatusBadge status="needs_you">Listen to it</StatusBadge>;
  if (clip.status === "done") return <StatusBadge status="done">Ready</StatusBadge>;
  return <StatusBadge status={clip.status} />;
}

/**
 * Clip per scene, the selected scene's player and word timings, and the voice settings.
 * With a `videoId` the settings are saved; without one (a sample video) they stay in the page.
 */
export function VoicePanel({
  scenes,
  settings,
  videoId,
}: {
  scenes: PanelScene[];
  settings: PanelSettings;
  videoId?: string;
}) {
  const [selectedId, setSelectedId] = useState(scenes[0].id);
  const [playRequest, setPlayRequest] = useState(0);
  const selected = scenes.find((scene) => scene.id === selectedId) ?? scenes[0];

  function play(sceneId: string) {
    setSelectedId(sceneId);
    setPlayRequest((count) => count + 1);
  }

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
              {scenes.map((scene) => {
                const number = sceneNumber(scene.position);
                const isSelected = scene.id === selected.id;
                return (
                  <tr key={scene.id} className={cn("border-t", isSelected && "bg-zinc-50")}>
                    <td className="px-5 py-3">
                      <span className="font-mono text-xs text-muted-foreground">{number}</span>{" "}
                      <span className="font-medium">{scene.title}</span>
                    </td>
                    <td className="px-2.5 py-3 font-mono text-[13px]">
                      {scene.clip?.duration ? formatClock(scene.clip.duration) : "—"}
                    </td>
                    <td className="px-2.5 py-3 text-muted-foreground">{scene.wordCount}</td>
                    <td className="px-2.5 py-3">
                      <ClipStatus clip={scene.clip} />
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={!scene.clip || scene.clip.status === "failed"}
                        aria-label={`Play scene ${number}`}
                        aria-pressed={isSelected}
                        onClick={() => play(scene.id)}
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
        <SceneTimings key={selected.id} scene={selected} playRequest={playRequest} />
      </Card>
      <VoiceSettingsCard initial={settings} videoId={videoId} />
    </div>
  );
}

/** The selected scene: its player, and each word with its time in the video. The word being
 * spoken is highlighted as the clip plays. */
function SceneTimings({ scene, playRequest }: { scene: PanelScene; playRequest: number }) {
  const audio = useRef<HTMLAudioElement>(null);
  const [time, setTime] = useState<number | null>(null);
  const clip = scene.clip;

  useEffect(() => {
    // A row's Play selects its scene and asks to play; nothing plays on page load.
    if (playRequest > 0) audio.current?.play().catch(() => undefined); // e.g. no audio device
  }, [playRequest]);

  const unheard = clip?.words.filter((word) => !word.heard).length ?? 0;
  return (
    <div className="flex flex-col gap-3 border-t px-5 py-4">
      <h3 className="font-semibold">Scene {sceneNumber(scene.position)} · word timings</h3>
      {clip?.problem && (
        <p
          role={clip.status === "failed" ? "alert" : "status"}
          className={cn("text-[13px]", clip.status === "failed" ? "text-destructive" : "text-amber-800")}
        >
          {clip.problem}
        </p>
      )}
      {clip?.audioUrl && (
        <audio
          ref={audio}
          controls
          preload="metadata"
          src={clip.audioUrl}
          className="w-full"
          aria-label={`Scene ${sceneNumber(scene.position)} voiceover`}
          onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
          onEnded={() => setTime(null)}
        />
      )}
      {clip && clip.words.length > 0 ? (
        <>
          <ul className="flex flex-wrap gap-1.5">
            {clip.words.map((word) => {
              const isSpoken = time !== null && time >= word.start && time < word.end;
              return (
                <li
                  key={word.index}
                  className={cn(
                    "rounded bg-muted px-2 py-1 font-mono text-xs",
                    !word.heard && "underline decoration-dotted underline-offset-4",
                    isSpoken && "bg-primary text-primary-foreground"
                  )}
                >
                  {word.word}{" "}
                  <span className={isSpoken ? "text-primary-foreground" : "text-zinc-600"}>
                    {formatTimestamp(scene.start + word.start)}
                  </span>
                </li>
              );
            })}
          </ul>
          {unheard > 0 && (
            <p className="text-xs text-muted-foreground">
              Dotted: Whisper didn&apos;t hear {unheard === 1 ? "this word" : `these ${unheard} words`}, so
              the time comes from the voice engine. Listen for a word said wrong.
            </p>
          )}
        </>
      ) : (
        !clip?.problem && <p className="text-[13px] text-muted-foreground">No clip for this scene yet.</p>
      )}
    </div>
  );
}

const VOICES = [
  {
    provider: "kokoro",
    name: "Kokoro · af_heart",
    tag: "Draft + default",
    description: "82M params, runs on CPU, word timestamps built in.",
  },
  {
    provider: "qwen_clone",
    name: "My voice · Qwen clone",
    tag: "Final render",
    description: "Sounds like me. Heavier, so it runs only on the final pass.",
  },
] as const;

function VoiceSettingsCard({ initial, videoId }: { initial: PanelSettings; videoId?: string }) {
  const router = useRouter();
  const commands = useVoiceCommands(videoId ?? "");
  const ids = { speed: useId(), gap: useId(), voice: useId() };
  const [settings, setSettings] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const isLive = videoId !== undefined;

  async function change(next: PanelSettings) {
    setSettings(next);
    if (!isLive) return;
    const failure = await commands.saveSettings(next);
    setError(failure);
    if (failure) setSettings(settings);
    else router.refresh();
  }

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
            // The Qwen clone isn't built yet (M7 ships Kokoro); the sample videos show the design.
            const isReady = voice.provider === "kokoro" || !isLive;
            return (
              <button
                key={voice.provider}
                type="button"
                role="radio"
                aria-checked={isChosen}
                disabled={!isReady || commands.isPending}
                onClick={() => change({ ...settings, provider: voice.provider })}
                className={cn(
                  "flex flex-col gap-1 rounded-lg border bg-card p-3.5 text-left disabled:cursor-not-allowed",
                  isChosen && "border-primary ring-1 ring-primary"
                )}
              >
                <span className="flex justify-between gap-2">
                  <span className="font-semibold">{voice.name}</span>
                  <Badge variant="outline" className="text-zinc-700">
                    {isReady ? voice.tag : "Not set up yet"}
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
              disabled={commands.isPending}
              onValueChange={(value) => change({ ...settings, speed: Number(value) })}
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
              value={String(settings.scene_gap_ms)}
              disabled={commands.isPending}
              onValueChange={(value) => change({ ...settings, scene_gap_ms: Number(value) })}
            >
              <SelectTrigger id={ids.gap} className="w-full">
                <SelectValue>{`${settings.scene_gap_ms} ms`}</SelectValue>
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
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        <CardDescription className="text-xs">
          Same TTSProvider interface, so switching voices never touches the timeline.
          {isLive && " A new speed marks every clip “Voice changed”: Regenerate changed redoes them."}
        </CardDescription>
      </CardContent>
    </Card>
  );
}
