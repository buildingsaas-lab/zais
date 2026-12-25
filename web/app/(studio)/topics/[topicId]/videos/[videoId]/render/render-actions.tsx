"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useRenderCommands } from "@/lib/render-commands";

/** Plan the scenes whose plan is missing or older than their narration. */
export function PlanVisuals({
  videoId,
  toPlan,
  isBusy,
}: {
  videoId: string;
  toPlan: number;
  isBusy: boolean;
}) {
  return (
    <Command
      videoId={videoId}
      run={(commands) => commands.planVisuals()}
      label={`Plan visuals (${toPlan})`}
      variant="outline"
      disabled={isBusy || toPlan === 0}
    />
  );
}

/** Render the video once every scene has a current plan and clip. */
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
  variant,
  disabled,
}: {
  videoId: string;
  run: (commands: ReturnType<typeof useRenderCommands>) => Promise<string | null>;
  label: string;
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
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
