import { useState } from "react";

import { api } from "@/lib/api";

/** Cancel or resume a job from a client component; the result arrives as job events. */
export function useJobCommands(jobId: string) {
  const [isPending, setIsPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const path = { params: { path: { job_id: jobId } } };

  async function send(command: () => Promise<{ error?: unknown }>) {
    setIsPending(true);
    setError(null);
    try {
      const { error: failure } = await command();
      if (failure) setError(errorMessage(failure));
    } catch {
      setError("Couldn't reach the API. Check it is running, then try again.");
    } finally {
      setIsPending(false);
    }
  }

  return {
    isPending,
    error,
    cancel: () => send(() => api.POST("/jobs/{job_id}/cancel", path)),
    resume: (budgetUsd: number) =>
      send(() => api.POST("/jobs/{job_id}/resume", { ...path, body: { budget_usd: budgetUsd } })),
  };
}

/** The API's `detail` message, or a generic one. */
export function errorMessage(failure: unknown): string {
  const detail = (failure as { detail?: unknown }).detail;
  return typeof detail === "string" ? detail : "That didn't work. Try again.";
}
