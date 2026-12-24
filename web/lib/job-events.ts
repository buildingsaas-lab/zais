import { useEffect, useState } from "react";

import { API_URL, type JobDetail, type JobEvent, type JobEventRecord, type Status } from "@/lib/api";

const FINAL: Status[] = ["done", "failed"];

/** The last event a job sends: it is done or failed. */
export function isFinal(event: JobEvent): boolean {
  return event.type === "job" && FINAL.includes(event.status);
}

/**
 * A job's events: the ones it had sent when the page loaded, then each new one as it arrives
 * over SSE. If the connection drops, the browser reconnects and the API carries on from the
 * last event it sent (`Last-Event-ID`), so nothing is missed or repeated.
 */
export function useJobEvents(job: JobDetail): JobEventRecord[] {
  const [records, setRecords] = useState(job.events);

  useEffect(() => {
    const last = job.events.at(-1);
    if (last && isFinal(last.event)) return;

    const after = last?.id ?? "0-0";
    const source = new EventSource(`${API_URL}/jobs/${job.id}/events?after=${after}`);
    source.onmessage = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as JobEvent; // typed by the API's JobEvent schema
      setRecords((current) => [...current, { id: message.lastEventId, event }]);
      if (isFinal(event)) source.close();
    };
    return () => source.close();
  }, [job]);

  return records;
}

/** Where the job stands, from its latest "job" event. */
export function jobState(records: JobEventRecord[]) {
  const states = records.flatMap((record) => (record.event.type === "job" ? [record.event] : []));
  const latest = states.at(-1);
  const started = states.find((state) => state.status === "running");
  return {
    status: latest?.status ?? ("not_started" as Status),
    stopReason: latest?.stop_reason ?? null,
    message: latest?.message ?? null,
    startedAt: started?.at ?? null,
  };
}

/** Seconds between two event times. */
export function secondsBetween(from: string, to: string): number {
  return Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / 1000));
}
