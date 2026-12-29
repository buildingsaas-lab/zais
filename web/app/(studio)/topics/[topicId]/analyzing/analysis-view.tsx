"use client";

import { cn } from "cn";
import { Check } from "lucide-react";
import Link from "next/link";

import { DecisionSignals } from "@/components/decision-signals";
import { StatTile } from "@/components/stat-tile";
import { StatusBadge, StatusBar, StatusDot } from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { analysisSteps, type AnalysisState, analysisState } from "@/lib/analysis";
import type { JobDetail, Status } from "@/lib/api";
import { formatClock } from "@/lib/format";
import { useJobCommands } from "@/lib/job-commands";
import { jobState, secondsBetween, useJobEvents } from "@/lib/job-events";
import { useLiveWorkers } from "@/lib/workers";

type JobState = ReturnType<typeof jobState>;

/** The line above the title: where the analysis is and how long it has taken. */
function headline(
  job: JobState,
  elapsed: number,
  liveWorkers: number | null,
  shortsOnly: boolean
): { status: Status; text: string } {
  const took = formatClock(elapsed);
  if (job.status === "not_started" && liveWorkers === 0) {
    return { status: "needs_you", text: "Queued · no worker is running" };
  }
  if (job.status === "not_started") {
    return { status: "not_started", text: "Queued · waiting for a worker" };
  }
  if (job.status === "running") return { status: "running", text: `Analyzing · ${took} elapsed` };
  if (job.stopReason === "over_budget") return { status: "needs_you", text: "Paused · over budget" };
  if (job.status === "done") {
    return { status: "done", text: `${shortsOnly ? "Shorts" : "Episode"} plan ready · took ${took}` };
  }
  if (job.stopReason === "cancelled") return { status: "failed", text: "Cancelled" };
  return { status: "failed", text: `Failed · ${job.message ?? "unknown error"}` };
}

/** Live progress of a topic analysis, from the analysis job's events. */
export function AnalysisView({
  topicId,
  topicTitle,
  shortsOnly,
  job,
}: {
  topicId: string;
  topicTitle: string;
  /** Only stand-alone shorts: the analysis plans shorts, not episodes. */
  shortsOnly: boolean;
  job: JobDetail;
}) {
  const records = useJobEvents(job);
  const state = analysisState(records, job.budget_usd);
  const current = jobState(records);
  const commands = useJobCommands(job.id);

  const startedAt = current.startedAt;
  const sinceStart = (at: string) => (startedAt ? secondsBetween(startedAt, at) : 0);
  const lastAt = records.at(-1)?.event.at;
  const isQueued = current.status === "not_started";
  const liveWorkers = useLiveWorkers(isQueued);
  const { status, text } = headline(current, lastAt ? sinceStart(lastAt) : 0, liveWorkers, shortsOnly);
  const isActive = isQueued || current.status === "running";
  const isPaused = current.status === "needs_you" && current.stopReason === "over_budget";
  const topicHref = `/topics/${topicId}`;

  return (
    <>
      <header className="flex flex-col gap-3.5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="flex items-center gap-2.5 text-[13px] font-medium text-muted-foreground">
              <StatusDot status={status} decorative />
              <span role="status">{text}</span>
            </p>
            <h1 className="mt-1.5 text-[28px] font-semibold tracking-tight">{topicTitle}</h1>
            <p className="mt-1 text-muted-foreground">
              {shortsOnly
                ? "You can leave this page. The research and shorts plan are saved on the topic."
                : "You can leave this page. The decision, research and episode plan are saved on the topic."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {current.status === "done" && (
              <Button asChild>
                <Link href={topicHref}>Open topic</Link>
              </Button>
            )}
            {isActive && (
              <Button variant="outline" disabled={commands.isPending} onClick={commands.cancel}>
                Cancel
              </Button>
            )}
            {isActive && (
              <Button variant="outline" asChild>
                <Link href="/topics">Run in background</Link>
              </Button>
            )}
          </div>
        </div>
        <Progress value={Math.round(state.progress * 100)} aria-label="Analysis progress" />
        {commands.error && (
          <p role="alert" className="text-sm text-destructive">
            {commands.error}
          </p>
        )}
      </header>

      {isQueued && liveWorkers === 0 && <NoWorker />}

      {isPaused && (
        <BudgetPaused
          state={state}
          isPending={commands.isPending}
          onRaise={commands.resume}
          onStop={commands.cancel}
        />
      )}

      <div className="flex flex-wrap items-start gap-5">
        <Card className="min-w-0 flex-[2_1_32rem] py-2">
          <CardContent>
            <ol>
              {analysisSteps(shortsOnly).map((step, index) => (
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
              <StatusDot status={status} />
            </CardHeader>
            <CardContent>
              <ol role="log" className="flex flex-col gap-3">
                {state.log.map((line) => (
                  <li key={line.id} className="flex gap-2.5 text-[13px] leading-snug">
                    <span className="shrink-0 pt-px font-mono text-xs text-muted-foreground">
                      {formatClock(sinceStart(line.at))}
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

/** The job is queued but nothing will run it: say how to start a worker. */
function NoWorker() {
  return (
    <section
      aria-labelledby="no-worker"
      className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3"
    >
      <h2 id="no-worker" className="font-semibold text-amber-900">
        No worker is running
      </h2>
      <p className="text-[13px] text-amber-900">
        Jobs run in a separate process. Start one from the repo root with{" "}
        <code className="rounded bg-amber-100 px-1 font-mono">make worker</code>; it picks up
        this analysis as soon as it starts.
      </p>
    </section>
  );
}

/** The job passed its budget and stopped: raise the budget and carry on, or stop here. */
function BudgetPaused({
  state,
  isPending,
  onRaise,
  onStop,
}: {
  state: AnalysisState;
  isPending: boolean;
  onRaise: (budgetUsd: number) => void;
  onStop: () => void;
}) {
  const raised = state.budgetUsd * 2;
  return (
    <section
      aria-labelledby="budget-paused"
      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3"
    >
      <div>
        <h2 id="budget-paused" className="font-semibold text-amber-900">
          Paused: this analysis passed its budget
        </h2>
        <p className="text-[13px] text-amber-900">
          Spent ${state.costUsd.toFixed(2)} of the ${state.budgetUsd.toFixed(2)} budget. Finished
          steps are kept, so it carries on from where it stopped.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button disabled={isPending} onClick={() => onRaise(raised)}>
          Raise to ${raised.toFixed(2)} and continue
        </Button>
        <Button variant="outline" disabled={isPending} onClick={onStop}>
          Stop
        </Button>
      </div>
    </section>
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

function formatBadge(format: NonNullable<AnalysisState["decision"]>["format"], videos: number): string {
  if (format === "shorts") return `Shorts only · up to ${videos}`;
  return format === "series" ? `Series · ${videos} videos` : "Single video";
}

function Decision({ state }: { state: AnalysisState }) {
  if (!state.decision) return null;
  const { format, videos, reason, signals } = state.decision;
  return (
    <div className="flex flex-col gap-3 rounded-md border bg-zinc-50 px-3 py-2.5">
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <Badge>{formatBadge(format, videos)}</Badge>
        <span className="text-muted-foreground">{reason}</span>
      </div>
      {signals.length > 0 && <DecisionSignals signals={signals} />}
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
