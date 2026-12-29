import { useState } from "react";

import { api, type RenderSettings } from "@/lib/api";
import { errorMessage } from "@/lib/job-commands";

const UNREACHABLE = "Couldn't reach the API. Check it is running, then try again.";

/** Write scenes, rewrite one, and render a video from a client component. Each returns an error
 * message, or null when it worked. */
export function useRenderCommands(videoId: string) {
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
    /** Writes only the scenes that are missing or older than their narration or clip. */
    writeScenes: () => send(() => api.POST("/videos/{video_id}/scenes/write", path)),
    /** Writes one scene again, changed as the note says (an empty note writes it afresh). */
    rewriteScene: (sceneId: string, note: string) =>
      send(() =>
        api.POST("/videos/{video_id}/scenes/{scene_id}/rewrite", {
          params: { path: { video_id: videoId, scene_id: sceneId } },
          body: { note },
        })
      ),
    render: () => send(() => api.POST("/videos/{video_id}/render", path)),
    saveSettings: (settings: RenderSettings) =>
      send(() => api.PUT("/videos/{video_id}/render/settings", { ...path, body: settings })),
  };
}
