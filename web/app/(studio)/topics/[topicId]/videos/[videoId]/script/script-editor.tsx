"use client";

import { cn } from "cn";
import { ExternalLink, TriangleAlert } from "lucide-react";
import { useId, useState } from "react";

import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { SceneEdit } from "@/lib/api";
import { countWords, formatClock, formatMinutes, readingSeconds, sceneNumber } from "@/lib/format";
import { VISUALS, type Visual } from "@/lib/mock";

/** A claim the narration states, and the source behind it. */
export type EditorClaim = {
  text: string;
  source?: { title: string; url?: string };
  /** A low-confidence claim (sample data). */
  flagged?: boolean;
};

/** A scene as the editor shows it, from the API or from the sample data. */
export type EditorScene = {
  id: string;
  position: number;
  title: string;
  narration: string;
  visual: Visual;
  /** Planned length in seconds; read from the narration when missing. */
  seconds?: number;
  /** Word the visual highlights when it is spoken (sample data; the render stage sets it). */
  highlightWord?: string;
  claims: EditorClaim[];
  /** Sentences that state a fact no claim covers: never passed as fact. */
  flaggedSentences: string[];
};

/** Saves an edit; resolves to an error message, or null when saved. */
export type SaveScene = (sceneId: string, edit: SceneEdit) => Promise<string | null>;

type SaveState = { status: "saving" | "saved" } | { status: "failed"; message: string };

function visualLabel(visual: Visual, form: "label" | "short"): string {
  return VISUALS.find((option) => option.key === visual)?.[form] ?? visual;
}

function sceneSeconds(scene: EditorScene): number {
  return scene.seconds ?? readingSeconds(countWords(scene.narration));
}

/**
 * Scene list, narration editor and the scene's sources. With `onSave`, each edit is saved as it
 * is made (narration when you leave the box); without it, edits stay in the page.
 */
export function ScriptEditor({
  scenes,
  readOnly,
  onSave,
}: {
  scenes: EditorScene[];
  readOnly: boolean;
  onSave?: SaveScene;
}) {
  const [selectedId, setSelectedId] = useState(scenes[0].id);
  const [edits, setEdits] = useState<Record<string, EditorScene>>({});
  const [saves, setSaves] = useState<Record<string, SaveState>>({});

  const original = scenes.find((candidate) => candidate.id === selectedId) ?? scenes[0];
  const scene = edits[original.id] ?? original;
  const totalSeconds = scenes.reduce((total, item) => total + sceneSeconds(edits[item.id] ?? item), 0);

  function update(change: Partial<EditorScene>) {
    setEdits((all) => ({ ...all, [scene.id]: { ...scene, ...change } }));
  }

  async function save(edit: SceneEdit) {
    if (!onSave) return;
    const id = scene.id;
    setSaves((all) => ({ ...all, [id]: { status: "saving" } }));
    const error = await onSave(id, edit);
    setSaves((all) => ({
      ...all,
      [id]: error ? { status: "failed", message: error } : { status: "saved" },
    }));
  }

  return (
    <div className="flex flex-wrap items-start gap-5">
      <Card className="flex-[1_1_15rem] gap-1 p-3">
        <div className="flex justify-between px-3 pt-1 pb-2">
          <h2 className="font-semibold">Scenes</h2>
          <span className="text-[13px] text-muted-foreground">
            {scenes.length} · {formatMinutes(totalSeconds)}
          </span>
        </div>
        <ul className="flex flex-col gap-1">
          {scenes.map((item) => {
            const isSelected = item.id === scene.id;
            const current = edits[item.id] ?? item;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setSelectedId(item.id)}
                  className={cn(
                    "flex w-full gap-3 rounded-md border border-transparent px-3 py-2.5 text-left hover:bg-muted",
                    isSelected && "border-border bg-muted"
                  )}
                >
                  <span className="pt-0.5 font-mono text-xs text-muted-foreground">
                    {sceneNumber(item.position)}
                  </span>
                  <span className="flex flex-col gap-0.5">
                    <span className="font-medium">{item.title}</span>
                    <span className="text-xs text-muted-foreground">
                      {visualLabel(current.visual, "short")} · {formatClock(sceneSeconds(current))}
                      {current.narration !== item.narration && " · Edited"}
                      {item.flaggedSentences.length > 0 && " · Flagged"}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </Card>

      <SceneEditor
        key={scene.id}
        scene={scene}
        saved={original.narration}
        saveState={saves[scene.id]}
        readOnly={readOnly}
        onChange={update}
        onSave={onSave ? save : undefined}
      />

      <SourcesPanel scene={scene} />
    </div>
  );
}

function SceneEditor({
  scene,
  saved,
  saveState,
  readOnly,
  onChange,
  onSave,
}: {
  scene: EditorScene;
  /** The narration as last loaded, to tell whether leaving the box needs a save. */
  saved: string;
  saveState?: SaveState;
  readOnly: boolean;
  onChange: (change: Partial<EditorScene>) => void;
  onSave?: (edit: SceneEdit) => void;
}) {
  const ids = { narration: useId(), visual: useId(), highlight: useId(), stats: useId() };
  const words = countWords(scene.narration);
  const seconds = readingSeconds(words);

  return (
    <Card className="min-w-0 flex-[3_1_26rem]">
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle className="text-lg font-semibold">
          <h2>
            Scene {scene.position} · {scene.title}
          </h2>
        </CardTitle>
        <Badge variant="outline" className="text-zinc-700">
          {visualLabel(scene.visual, "short")} · {formatClock(sceneSeconds(scene))}
        </Badge>
      </CardHeader>
      <CardContent className="gap-5">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={ids.narration}>Narration</Label>
          <Textarea
            id={ids.narration}
            rows={7}
            value={scene.narration}
            readOnly={readOnly}
            onChange={(event) => onChange({ narration: event.target.value })}
            onBlur={() => {
              const narration = scene.narration.trim();
              if (narration && narration !== saved) onSave?.({ narration });
            }}
            aria-describedby={ids.stats}
            className="resize-y leading-relaxed"
          />
          <p id={ids.stats} className="text-xs text-muted-foreground">
            {words} words · reads in about {seconds < 60 ? `${seconds}s` : formatClock(seconds)} at
            1.0× with Kokoro af_heart
            {saveState && <SaveNote state={saveState} />}
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={ids.visual}>Visual</Label>
            <Select
              value={scene.visual}
              onValueChange={(value) => {
                const visual = value as Visual;
                onChange({ visual });
                onSave?.({ visual });
              }}
              disabled={readOnly}
            >
              <SelectTrigger id={ids.visual} className="w-full">
                <SelectValue>{visualLabel(scene.visual, "label")}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {VISUALS.map((option) => (
                  <SelectItem key={option.key} value={option.key}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {scene.highlightWord !== undefined && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor={ids.highlight}>Highlight on word</Label>
              <Input
                id={ids.highlight}
                value={scene.highlightWord}
                readOnly={readOnly}
                onChange={(event) => onChange({ highlightWord: event.target.value })}
                className="font-mono"
              />
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function SaveNote({ state }: { state: SaveState }) {
  if (state.status === "failed") {
    return (
      <span role="alert" className="text-destructive">
        {" "}
        · Not saved: {state.message}
      </span>
    );
  }
  return <span role="status"> · {state.status === "saving" ? "Saving…" : "Saved"}</span>;
}

function SourcesPanel({ scene }: { scene: EditorScene }) {
  const isEmpty = scene.claims.length === 0 && scene.flaggedSentences.length === 0;
  return (
    <Card className="flex-[1_1_17rem]">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Sources for this scene</h2>
        </CardTitle>
        <CardDescription>Every claim links to one</CardDescription>
      </CardHeader>
      <CardContent className="gap-3.5">
        {isEmpty && (
          <p className="text-[13px] text-muted-foreground">No factual claims in this scene.</p>
        )}
        {scene.flaggedSentences.length > 0 && (
          <ul className="flex flex-col gap-3.5">
            {scene.flaggedSentences.map((sentence) => (
              <li key={sentence} className="rounded-md border border-amber-300 bg-amber-50 p-3">
                <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-amber-900">
                  <TriangleAlert aria-hidden className="size-3.5" />
                  No source: reword it, or cut it
                </p>
                <p className="leading-normal">{sentence}</p>
              </li>
            ))}
          </ul>
        )}
        {scene.claims.length > 0 && (
          <ul className="flex flex-col gap-3.5">
            {scene.claims.map((claim) => (
              <li
                key={claim.text}
                className={cn(
                  "rounded-md border p-3",
                  claim.flagged && "border-amber-300 bg-amber-50"
                )}
              >
                <div className="mb-1.5 flex justify-between gap-2">
                  <StatusBadge status={claim.flagged ? "needs_you" : "done"}>
                    {claim.flagged ? "Low · flagged" : "Sourced"}
                  </StatusBadge>
                  {claim.source && <SourceLink source={claim.source} />}
                </div>
                <p className="leading-normal">{claim.text}</p>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function SourceLink({ source }: { source: { title: string; url?: string } }) {
  if (!source.url) {
    return <span className="text-xs text-muted-foreground">{source.title}</span>;
  }
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex min-w-0 items-center gap-1 text-xs text-muted-foreground underline-offset-4 hover:underline"
    >
      <span className="truncate">{source.title}</span>
      <ExternalLink aria-hidden className="size-3 shrink-0" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}
