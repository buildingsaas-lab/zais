"use client";

import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";

/**
 * Starts a render job and puts its id in the URL, so the critic log follows it (and still does
 * after a reload). Until M8 this starts the dummy render job.
 */
export function RerenderButton({ scenePosition }: { scenePosition: number }) {
  const router = useRouter();
  const pathname = usePathname();
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function rerender() {
    setIsStarting(true);
    setError(null);
    try {
      const { data } = await api.POST("/jobs/render-demo", {
        body: { scene_position: scenePosition },
      });
      if (data) router.replace(`${pathname}?job=${data.id}`);
      else setError("Couldn't start the render. Try again.");
    } catch {
      setError("Couldn't reach the API. Check it is running, then try again.");
    } finally {
      setIsStarting(false);
    }
  }

  return (
    <>
      <Button variant="outline" disabled={isStarting} onClick={rerender}>
        {isStarting ? "Starting…" : "Re-render scene"}
      </Button>
      {error && (
        <p role="alert" className="basis-full text-sm text-destructive">
          {error}
        </p>
      )}
    </>
  );
}
