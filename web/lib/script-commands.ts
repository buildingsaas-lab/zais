import { useState } from "react";

import { api, type SceneEdit } from "@/lib/api";
import { errorMessage } from "@/lib/job-commands";

const UNREACHABLE = "Couldn't reach the API. Check it is running, then try again.";

/** Write, edit and review a video's script from a client component. Each returns an error
 * message, or null when it worked. */
export function useScriptCommands(videoId: string) {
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
    /** With `shorts`, Claude also picks up to 3 moments to write as 9:16 shorts. */
    write: (shorts = false) =>
      send(() => api.POST("/videos/{video_id}/script", { ...path, body: { shorts } })),
    approve: () =>
      send(() => api.POST("/videos/{video_id}/script/review", { ...path, body: { action: "approve", note: "" } })),
    requestChanges: (note: string) =>
      send(() =>
        api.POST("/videos/{video_id}/script/review", {
          ...path,
          body: { action: "revise", note },
        })
      ),
  };
}

/** Save one scene's edit; doesn't block other commands. */
export async function saveScene(
  videoId: string,
  sceneId: string,
  edit: SceneEdit
): Promise<string | null> {
  try {
    const { error } = await api.PATCH("/videos/{video_id}/scenes/{scene_id}", {
      params: { path: { video_id: videoId, scene_id: sceneId } },
      body: edit,
    });
    return error ? errorMessage(error) : null;
  } catch {
    return UNREACHABLE;
  }
}
