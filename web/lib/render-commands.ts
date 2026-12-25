import { useState } from "react";

import { api, type RenderSettings, type SceneVisualPlan } from "@/lib/api";
import { errorMessage } from "@/lib/job-commands";

const UNREACHABLE = "Couldn't reach the API. Check it is running, then try again.";

/** Plan, review and render a video from a client component. Each returns an error message, or
 * null when it worked. */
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
    /** Plans only the scenes whose plan is missing or older than their narration. */
    planVisuals: () => send(() => api.POST("/videos/{video_id}/visuals", path)),
    render: () => send(() => api.POST("/videos/{video_id}/render", path)),
    saveSettings: (settings: RenderSettings) =>
      send(() => api.PUT("/videos/{video_id}/render/settings", { ...path, body: settings })),
    saveVisual: (sceneId: string, plan: SceneVisualPlan) =>
      send(() =>
        api.PUT("/videos/{video_id}/scenes/{scene_id}/visual", {
          params: { path: { video_id: videoId, scene_id: sceneId } },
          body: plan,
        })
      ),
  };
}
