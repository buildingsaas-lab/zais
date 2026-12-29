"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useRenderCommands } from "@/lib/render-commands";

/** Write the scenes that are missing or older than their narration or clip. Claude Code writes
 * on its plan; the API, if it has to step in, is held to the budget shown. */
export function WriteScenes({
  videoId,
  toWrite,
  budget,
  isBusy,
}: {
  videoId: string;
  toWrite: number;
  budget: number;
  isBusy: boolean;
}) {
  return (
    <Command
      videoId={videoId}
      run={(commands) => commands.writeScenes()}
      label={`Write scenes (${toWrite})`}
      hint={`On your Claude plan; the API, if needed, up to $${budget.toFixed(2)}`}
      variant="outline"
      disabled={isBusy || toWrite === 0}
    />
  );
}

/** Render the video once every scene is written for its current clip. */
export function RenderVideo({
  videoId,
  hasRender,
  disabled,
}: {
  videoId: string;
  hasRender: boolean;
  disabled: boolean;
}) {
  return (
    <Command
      videoId={videoId}
      run={(commands) => commands.render()}
      label={hasRender ? "Render again" : "Render video"}
      variant="default"
      disabled={disabled}
    />
  );
}

function Command({
  videoId,
  run,
  label,
  hint,
  variant,
  disabled,
}: {
  videoId: string;
  run: (commands: ReturnType<typeof useRenderCommands>) => Promise<string | null>;
  label: string;
  hint?: string;
  variant: "default" | "outline";
  disabled: boolean;
}) {
  const router = useRouter();
  const commands = useRenderCommands(videoId);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    const failure = await run(commands);
    setError(failure);
    if (!failure) router.refresh();
  }

  return (
    <div className="flex flex-col items-end gap-1.5">
      <Button variant={variant} disabled={disabled || commands.isPending} onClick={start}>
        {commands.isPending ? "Starting…" : label}
      </Button>
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
