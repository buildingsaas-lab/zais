"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { StatusDot } from "@/components/status";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import type { JobDetail } from "@/lib/api";
import { jobState, useJobEvents } from "@/lib/job-events";

/** Live progress of a job a stage page waits for (finishing the script, making the voiceover,
 * planning visuals): a line per finished scene, and the page reloads when the job stops. */
export function JobProgress({
  job,
  title,
  description,
}: {
  job: JobDetail;
  title: string;
  description: string;
}) {
  const router = useRouter();
  const records = useJobEvents(job);
  const state = jobState(records);
  const progress = records.reduce(
    (value, record) => (record.event.type === "progress" ? record.event.value : value),
    job.progress
  );
  const logs = records.flatMap((record) => (record.event.type === "log" ? [record.event] : []));

  useEffect(() => {
    if (state.status !== "running" && state.status !== "not_started") router.refresh();
  }, [state.status, router]);

  return (
    <Card className="max-w-3xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{title}</h2>
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="gap-3">
        <Progress value={Math.round(progress * 100)} aria-label={`${title} progress`} />
        <ol role="log" aria-live="polite" className="flex flex-col gap-1.5 text-[13px]">
          {logs.slice(-8).map((log, index) => (
            <li key={`${index}-${log.title}`} className="flex items-baseline gap-2">
              {log.status && <StatusDot status={log.status} className="translate-y-[-1px]" />}
              <span>
                <span className="font-medium">{log.title}</span>
                {log.detail && <span className="text-muted-foreground"> · {log.detail}</span>}
              </span>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
