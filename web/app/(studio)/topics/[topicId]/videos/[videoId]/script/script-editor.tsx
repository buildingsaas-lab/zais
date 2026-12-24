"use client";

import { cn } from "cn";
import { useId, useState } from "react";

import { StatusBadge } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { countWords, formatClock, formatMinutes, readingSeconds, sceneNumber } from "@/lib/format";
import { type MockScene, type MockSource, VISUALS, type Visual } from "@/lib/mock";

type SceneEdit = Pick<MockScene, "narration" | "visual" | "highlightWord">;

function visualLabel(visual: Visual, form: "label" | "short"): string {
  return VISUALS.find((option) => option.key === visual)?.[form] ?? visual;
}

/**
 * Scene list, narration editor and the scene's sources. Mock for M2: edits stay in this page.
 * M6 saves them, and an edited scene marks only its own voiceover clip and render as stale.
 */
export function ScriptEditor({
  scenes,
  sources,
  readOnly,
}: {
  scenes: MockScene[];
  sources: MockSource[];
  readOnly: boolean;
}) {
  const [selectedId, setSelectedId] = useState(scenes[0].id);
  const [edits, setEdits] = useState<Record<string, SceneEdit>>({});

  const scene = scenes.find((candidate) => candidate.id === selectedId) ?? scenes[0];
  const current: SceneEdit = edits[scene.id] ?? scene;
  const totalSeconds = scenes.reduce((total, item) => total + item.duration, 0);

  function update(change: Partial<SceneEdit>) {
    setEdits((all) => ({ ...all, [scene.id]: { ...current, ...change } }));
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
            const edit = edits[item.id];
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
                      {visualLabel(edit?.visual ?? item.visual, "short")} · {formatClock(item.duration)}
                      {edit && edit.narration !== item.narration && " · Edited"}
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
        current={current}
        readOnly={readOnly}
        onChange={update}
      />

      <SourcesPanel scene={scene} sources={sources} />
    </div>
  );
}

function SceneEditor({
  scene,
  current,
  readOnly,
  onChange,
}: {
  scene: MockScene;
  current: SceneEdit;
  readOnly: boolean;
  onChange: (change: Partial<SceneEdit>) => void;
}) {
  const ids = { narration: useId(), visual: useId(), highlight: useId(), stats: useId() };
  const words = countWords(current.narration);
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
          {visualLabel(current.visual, "short")} · {formatClock(scene.duration)}
        </Badge>
      </CardHeader>
      <CardContent className="gap-5">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={ids.narration}>Narration</Label>
          <Textarea
            id={ids.narration}
            rows={7}
            value={current.narration}
            readOnly={readOnly}
            onChange={(event) => onChange({ narration: event.target.value })}
            aria-describedby={ids.stats}
            className="resize-y leading-relaxed"
          />
          <p id={ids.stats} className="text-xs text-muted-foreground">
            {words} words · reads in about {seconds < 60 ? `${seconds}s` : formatClock(seconds)} at
            1.0× with Kokoro af_heart
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={ids.visual}>Visual</Label>
            <Select
              value={current.visual}
              onValueChange={(visual) => onChange({ visual: visual as Visual })}
              disabled={readOnly}
            >
              <SelectTrigger id={ids.visual} className="w-full">
                <SelectValue>{visualLabel(current.visual, "label")}</SelectValue>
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
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={ids.highlight}>Highlight on word</Label>
            <Input
              id={ids.highlight}
              value={current.highlightWord}
              readOnly={readOnly}
              onChange={(event) => onChange({ highlightWord: event.target.value })}
              className="font-mono"
            />
          </div>
        </div>
        {!readOnly && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline">Rewrite hook</Button>
            <Button variant="outline">Shorter</Button>
            <Button variant="outline">More like me</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SourcesPanel({ scene, sources }: { scene: MockScene; sources: MockSource[] }) {
  const sourceTitle = (id: string) => sources.find((source) => source.id === id)?.title ?? id;
  const hasFlagged = scene.claims.some((claim) => claim.flagged);

  return (
    <Card className="flex-[1_1_17rem]">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Sources for this scene</h2>
        </CardTitle>
        <CardDescription>Every claim links to one</CardDescription>
      </CardHeader>
      <CardContent className="gap-3.5">
        {scene.claims.length === 0 ? (
          <p className="text-[13px] text-muted-foreground">No factual claims in this scene.</p>
        ) : (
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
                    {claim.flagged ? "Low · flagged" : "High"}
                  </StatusBadge>
                  <span className="text-xs text-muted-foreground">{sourceTitle(claim.sourceId)}</span>
                </div>
                <p className="leading-normal">{claim.text}</p>
              </li>
            ))}
          </ul>
        )}
        {hasFlagged && <Button variant="outline">Send flagged fact back to research</Button>}
      </CardContent>
    </Card>
  );
}
