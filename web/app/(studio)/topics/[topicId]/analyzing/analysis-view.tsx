"use client";

import { cn } from "cn";
import { Check } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { StatTile } from "@/components/stat-tile";
import { StatusBadge, StatusBar, StatusDot } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import type { Status } from "@/lib/api";
import { formatClock } from "@/lib/format";
import {
  ANALYSIS_STEPS,
  type AnalysisState,
  analysisAt,
  mockDuration,
  mockTimeline,
} from "@/lib/mock-analysis";

function timeLeft(seconds: number): string {
  return seconds < 60 ? "under a minute left" : `about ${Math.round(seconds / 60)} min left`;
}

/**
 * Live progress of a topic analysis. Mock for M2: replays `mockTimeline` one second at a time.
 * M3 swaps the timer for the job's SSE stream and keeps the same state shape.
 */
export function AnalysisView({ topicId, topicTitle }: { topicId: string; topicTitle: string }) {
  const [elapsed, setElapsed] = useState(0);
  const isFinished = elapsed >= mockDuration;

  useEffect(() => {
    if (isFinished) return;
    const timer = setInterval(() => setElapsed((seconds) => seconds + 1), 1000);
    return () => clearInterval(timer);
  }, [isFinished]);

  const state = analysisAt(mockTimeline, elapsed);
  const topicHref = `/topics/${topicId}`;

  return (
    <>
      <header className="flex flex-col gap-3.5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="flex items-center gap-2.5 text-[13px] font-medium text-muted-foreground">
              <StatusDot status={isFinished ? "needs_you" : "running"} decorative />
              <span role="status">
                {isFinished
                  ? `Episode plan needs you · took ${formatClock(elapsed)}`
                  : `Analyzing · ${formatClock(elapsed)} elapsed · ${timeLeft(mockDuration - elapsed)}`}
              </span>
            </p>
            <h1 className="mt-1.5 text-[28px] font-semibold tracking-tight">{topicTitle}</h1>
            <p className="mt-1 text-muted-foreground">
              You can leave this page. Zais will tell you when the episode plan needs you.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {isFinished ? (
              <Button asChild>
                <Link href={topicHref}>Review episode plan</Link>
              </Button>
            ) : (
              <>
                <Button variant="outline" asChild>
                  <Link href="/topics">Cancel</Link>
                </Button>
                <Button variant="outline" asChild>
                  <Link href="/topics">Run in background</Link>
                </Button>
              </>
            )}
          </div>
        </div>
        <Progress value={Math.round(state.progress * 100)} aria-label="Analysis progress" />
      </header>

      <div className="flex flex-wrap items-start gap-5">
        <Card className="min-w-0 flex-[2_1_32rem] py-2">
          <CardContent>
            <ol>
              {ANALYSIS_STEPS.map((step, index) => (
                <li key={step.key} className="flex gap-4 border-t py-4 first:border-t-0">
                  <StepMarker status={state.steps[step.key]} number={index + 1} />
                  <div className="flex min-w-0 flex-1 flex-col gap-2.5">
                    <div className="flex flex-wrap justify-between gap-3">
                      <div>
                        <h2 className="font-semibold">{step.title}</h2>
                        <p className="mt-0.5 text-[13px] text-muted-foreground">
                          {step.description}
                        </p>
                      </div>
                      <StepBadge status={state.steps[step.key]} />
                    </div>
                    {step.key === "analyze" && <Decision state={state} />}
                    {step.key === "research" && <Workers state={state} />}
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>

        <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
          <Card>
            <CardHeader className="flex items-center justify-between">
              <CardTitle className="text-base font-semibold">
                <h2>Live activity</h2>
              </CardTitle>
              <StatusDot status={isFinished ? "needs_you" : "running"} />
            </CardHeader>
            <CardContent>
              <ol role="log" className="flex flex-col gap-3">
                {state.log.map((line) => (
                  <li key={line.at} className="flex gap-2.5 text-[13px] leading-snug">
                    <span className="shrink-0 pt-px font-mono text-xs text-muted-foreground">
                      {formatClock(line.at)}
                    </span>
                    <span>{line.message}</span>
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base font-semibold">
                <h2>So far</h2>
              </CardTitle>
            </CardHeader>
            <CardContent className="gap-3">
              <dl className="grid grid-cols-3 gap-2">
                <StatTile label="Sources" value={state.sources} />
                <StatTile label="Facts" value={state.facts} />
                <StatTile
                  label={`of $${state.budgetUsd.toFixed(2)} budget`}
                  value={`$${state.costUsd.toFixed(2)}`}
                />
              </dl>
              <Button variant="outline" size="sm" asChild>
                <Link href={topicHref}>Preview topic page</Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}

function StepMarker({ status, number }: { status: Status; number: number }) {
  if (status === "done") {
    return (
      <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
        <Check className="size-3.5" aria-hidden />
      </span>
    );
  }
  const ring =
    status === "running"
      ? "border-2 border-blue-600 text-blue-800"
      : status === "needs_you"
        ? "border-2 border-amber-600 text-amber-800"
        : "border border-zinc-300 text-zinc-600";
  return (
    <span
      aria-hidden
      className={cn(
        "flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
        ring
      )}
    >
      {number}
    </span>
  );
}

function StepBadge({ status }: { status: Status }) {
  if (status === "not_started") {
    return (
      <Badge variant="outline" className="text-zinc-600">
        Waiting
      </Badge>
    );
  }
  if (status === "done") {
    return <Badge variant="secondary">Done</Badge>;
  }
  return <StatusBadge status={status} />;
}

function Decision({ state }: { state: AnalysisState }) {
  if (!state.decision) return null;
  const { format, videos, reason } = state.decision;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md border bg-zinc-50 px-3 py-2.5 text-[13px]">
      <Badge>{format === "series" ? `Series · ${videos} videos` : "Single video"}</Badge>
      <span className="text-muted-foreground">{reason}</span>
    </div>
  );
}

function Workers({ state }: { state: AnalysisState }) {
  if (state.workers.length === 0) return null;
  return (
    <ul className="grid grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] gap-2.5">
      {state.workers.map((worker) => (
        <li key={worker.name} className="flex flex-col gap-2 rounded-md border px-3 py-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[13px] font-medium">{worker.name}</span>
            <StatusDot status={worker.status} />
          </div>
          <span className="block h-1 rounded-full bg-muted">
            <StatusBar
              status={worker.status}
              className="h-1 transition-[width]"
              style={{ width: `${Math.round(worker.progress * 100)}%` }}
            />
          </span>
          <span className="text-xs text-muted-foreground">{worker.note}</span>
        </li>
      ))}
    </ul>
  );
}
