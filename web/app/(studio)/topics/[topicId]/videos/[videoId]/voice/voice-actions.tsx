"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useVoiceCommands } from "@/lib/voice-commands";

/** Make the voiceover, or only the clips that changed since. */
export function MakeVoiceover({
  videoId,
  toMake,
  hasClips,
  isBusy,
  label,
}: {
  videoId: string;
  toMake: number;
  hasClips: boolean;
  isBusy: boolean;
  label?: string;
}) {
  const router = useRouter();
  const commands = useVoiceCommands(videoId);
  const [error, setError] = useState<string | null>(null);

  async function make() {
    const failure = await commands.make();
    setError(failure);
    if (!failure) router.refresh();
  }

  const text = label ?? (hasClips ? `Regenerate changed${toMake > 0 ? ` (${toMake})` : ""}` : "Make voiceover");
  return (
    <div className="flex flex-col items-end gap-1.5">
      <Button
        variant={hasClips ? "outline" : "default"}
        disabled={commands.isPending || isBusy || toMake === 0}
        onClick={make}
      >
        {text}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
