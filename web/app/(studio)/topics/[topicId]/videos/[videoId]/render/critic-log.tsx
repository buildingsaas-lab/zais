"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { StatusBadge, StatusDot } from "@/components/status";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { JobDetail, RenderOut } from "@/lib/api";
import { sceneNumber } from "@/lib/format";
import { jobState, useJobEvents } from "@/lib/job-events";
import { criticFromEvents, type RenderCritic } from "@/lib/render-critic";

function criticBadge(render: RenderCritic): string {
  const tries = `try ${render.attempt} of ${render.maxAttempts}`;
  if (render.status === "not_started") return "Queued";
  if (render.status === "done") return render.attempt === 0 ? "Reused" : `Passed on ${tries}`;
  if (render.status === "failed") return `Stopped on ${tries}`;
  if (render.attempt === 0) return "Starting";
  return render.scenePosition ? `Scene ${sceneNumber(render.scenePosition)} · ${tries}` : tries;
}

/** The critic log of a stored render. */
export function renderCritic(render: RenderOut): RenderCritic {
  return {
    status: render.status,
    attempt: render.attempt,
    maxAttempts: render.max_attempts,
    scenePosition: null,
    log: render.critic_log.map((entry) => ({ ...entry, detail: entry.detail ?? "" })),
  };
}

/** The critic log of a render job as it runs; the page reloads when the job stops. */
export function LiveCriticLog({ job }: { job: JobDetail }) {
  const router = useRouter();
  const records = useJobEvents(job);
  const status = jobState(records).status;

  useEffect(() => {
    if (status !== "running" && status !== "not_started") router.refresh();
  }, [status, router]);

  return <CriticLog render={criticFromEvents(records)} />;
}

export function CriticLog({ render }: { render: RenderCritic }) {
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle className="text-base font-semibold">
          <h2>Render critic</h2>
        </CardTitle>
        <StatusBadge status={render.status}>{criticBadge(render)}</StatusBadge>
      </CardHeader>
      <CardContent>
        <ol role="log" aria-live="polite" className="flex flex-col gap-3">
          {render.log.map((entry, index) => (
            <li key={`${index}-${entry.title}`} className="flex items-start gap-2.5">
              <StatusDot status={entry.status} className="mt-1.5" />
              <div className="min-w-0">
                <p className="font-medium">{entry.title}</p>
                {entry.detail && (
                  <p className="text-[13px] leading-normal break-words text-muted-foreground">
                    {entry.detail}
                  </p>
                )}
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
