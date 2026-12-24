import { useState } from "react";

import { api, type VoiceSettings } from "@/lib/api";
import { errorMessage } from "@/lib/job-commands";

const UNREACHABLE = "Couldn't reach the API. Check it is running, then try again.";

/** Make a video's voiceover and change its voice settings from a client component. Each returns
 * an error message, or null when it worked. */
export function useVoiceCommands(videoId: string) {
  const [isPending, setIsPending] = useState(false);
  const path = { params: { path: { video_id: videoId } } };

  async function send(command: () => Promise<{ error?: unknown }>): Promise<string | null> {
    setIsPending(true);
    try {
      const { error } = await command();
      return error ? errorMessage(error) : null;
    } catch {
      return UNREACHABLE;
    } finally {
      setIsPending(false);
    }
  }

  return {
    isPending,
    /** Makes only the clips that are missing, stale or failed. */
    make: () => send(() => api.POST("/videos/{video_id}/voiceover", path)),
    saveSettings: (settings: VoiceSettings) =>
      send(() => api.PUT("/videos/{video_id}/voiceover/settings", { ...path, body: settings })),
  };
}
