"use client";

import { cn } from "cn";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { StatusDot } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { RenderScene, Status, VisualState } from "@/lib/api";
import { useRenderCommands } from "@/lib/render-commands";

export const VISUAL_STATUS: Record<VisualState, { status: Status; label: string }> = {
  ready: { status: "done", label: "written" },
  stale: { status: "needs_you", label: "written for an older narration or clip" },
  missing: { status: "not_started", label: "not written yet" },
};

const PROVIDERS: Record<string, string> = {
  "claude-code": "Claude Code",
  anthropic: "Claude API",
  ollama: "Local model",
};

/** A writer's `provider:model` name, in words. */
export function writerLabel(name: string): string {
  if (name === "title_card") return "Title card";
  const [provider, ...model] = name.split(":");
  const label = PROVIDERS[provider] ?? provider;
  return model.length ? `${label} · ${model.join(":")}` : label;
}

/**
 * What the selected scene shows as written: a few stills, who wrote it and what it shows. A note
 * rewrites it: the writer changes the scene as the note asks, and keeps the note for next time.
 */
export function SceneWriting({
  videoId,
  scene,
  isBusy,
  isVertical = false,
}: {
  videoId: string;
  scene: RenderScene;
  isBusy: boolean;
  /** A short's scenes are 9:16: their stills stand upright. */
  isVertical?: boolean;
}) {
  const router = useRouter();
  const commands = useRenderCommands(videoId);
  const [note, setNote] = useState(scene.note);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const state = VISUAL_STATUS[scene.visual_state];
  const isTitleCard = scene.writer === "title_card";

  async function rewrite() {
    const failure = await commands.rewriteScene(scene.scene_id, note);
    setError(failure);
    if (!failure) router.refresh();
  }

  return (
    <section aria-labelledby={`${id}-heading`} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={`${id}-heading`} className="font-semibold">
          What scene {scene.position} shows
        </h3>
        <span className="flex items-center gap-1.5 text-[13px] text-muted-foreground">
          <StatusDot status={state.status} />
          {state.label}
        </span>
      </div>

      {scene.stills.length > 0 && (
        <ul
          className={cn("grid grid-cols-3 gap-2", isVertical && "max-w-md")}
          aria-label={`Stills of scene ${scene.position}`}
        >
          {scene.stills.map((still, index) => (
            <li key={still}>
              {/* Small JPEGs straight from the media store: nothing for next/image to do. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={still}
                alt={`Scene ${scene.position}, ${["early", "middle", "late"][index] ?? "a moment"} on`}
                className={cn(
                  isVertical ? "aspect-[9/16]" : "aspect-video",
                  "w-full rounded-md bg-zinc-950 object-cover"
                )}
                loading="lazy"
              />
            </li>
          ))}
        </ul>
      )}

      {scene.writer ? (
        <div className="flex flex-col gap-1.5">
          <Badge variant="outline">{writerLabel(scene.writer)}</Badge>
          <p className="text-sm">
            {isTitleCard
              ? "No writer could write this scene, so it shows its title card. Rewrite it to try again."
              : scene.summary || "Written."}
          </p>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          {scene.can_write
            ? "Not written yet: write the scenes to see it."
            : "It can be written once its voiceover clip is ready."}
        </p>
      )}

      <div className="flex flex-col gap-1.5">
        <Label htmlFor={`${id}-note`}>Direction for this scene</Label>
        <Textarea
          id={`${id}-note`}
          rows={2}
          value={note}
          maxLength={1000}
          placeholder="Show the code bigger, put the reviewer on the right…"
          onChange={(event) => setNote(event.target.value)}
          aria-describedby={`${id}-note-hint`}
        />
        <p id={`${id}-note-hint`} className="text-xs text-muted-foreground">
          The writer changes the scene as this asks, and keeps it in mind every time the scene is
          written. With no direction, the scene is written afresh.
        </p>
      </div>
      <div>
        <Button
          variant="outline"
          onClick={rewrite}
          disabled={!scene.can_write || isBusy || commands.isPending}
        >
          {commands.isPending ? "Starting…" : scene.writer ? "Rewrite scene" : "Write scene"}
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  );
}
