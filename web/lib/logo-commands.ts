import { useState } from "react";

import { API_URL, api } from "@/lib/api";
import { errorMessage } from "@/lib/job-commands";

const UNREACHABLE = "Couldn't reach the API. Check it is running, then try again.";
export const MAX_LOGO_BYTES = 5 * 1024 * 1024;

/** Upload a logo, make one the default, or remove one, from a client component. Each returns an
 * error message, or null when it worked. */
export function useLogoCommands() {
  const [isPending, setIsPending] = useState(false);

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
    /** Sent as a form, as a file input gives it; the same file twice is one logo. */
    upload: (file: File) =>
      send(async () => {
        const body = new FormData();
        body.append("file", file);
        const response = await fetch(`${API_URL}/logos`, { method: "POST", body });
        if (response.ok) return {};
        return { error: (await response.json().catch(() => ({}))) as unknown };
      }),
    /** null makes the brand's mark the default again. */
    makeDefault: (logoId: string | null) =>
      send(() => api.PUT("/logos/default", { body: { logo_id: logoId } })),
    remove: (logoId: string) =>
      send(() => api.DELETE("/logos/{logo_id}", { params: { path: { logo_id: logoId } } })),
  };
}
