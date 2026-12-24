import { useEffect, useState } from "react";

import { api } from "@/lib/api";

const POLL_MS = 5_000;

/**
 * While `isWaiting` (a job is queued), how many workers are running, checked every few seconds.
 * Null until the first answer, or when the API can't be reached.
 */
export function useLiveWorkers(isWaiting: boolean): number | null {
  const [alive, setAlive] = useState<number | null>(null);

  useEffect(() => {
    if (!isWaiting) return;
    let isCurrent = true;
    async function check() {
      try {
        const { data } = await api.GET("/workers", { cache: "no-store" });
        if (isCurrent) setAlive(data?.alive ?? null);
      } catch {
        if (isCurrent) setAlive(null);
      }
    }
    void check();
    const timer = setInterval(check, POLL_MS);
    return () => {
      isCurrent = false;
      clearInterval(timer);
    };
  }, [isWaiting]);

  return alive;
}
