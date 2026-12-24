"use client";

import { Button } from "@/components/ui/button";

/** The video couldn't load (the API is down): say so, and offer a retry. */
export default function VideoError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3">
      <p className="text-muted-foreground">
        Couldn&apos;t load this video: the API isn&apos;t answering.
      </p>
      <Button variant="outline" onClick={() => retry()}>
        Try again
      </Button>
    </div>
  );
}
