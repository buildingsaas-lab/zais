import { cn } from "cn";

import { Badge } from "@/components/ui/badge";
import type { Status } from "@/lib/api";

/** Colours from design/DESIGN_HANDOFF.md (failed is not in the design; it uses red). */
const STATUS_STYLES: Record<Status, { label: string; dot: string; bar: string; badge: string }> = {
  done: {
    label: "Done",
    dot: "bg-green-600",
    bar: "bg-green-600",
    badge: "border-green-300 bg-green-50 text-green-800",
  },
  needs_you: {
    label: "Needs you",
    dot: "bg-amber-600",
    bar: "bg-amber-600",
    badge: "border-amber-300 bg-amber-50 text-amber-800",
  },
  running: {
    label: "Running",
    dot: "bg-blue-600 motion-safe:animate-pulse",
    bar: "bg-blue-600 motion-safe:animate-pulse",
    badge: "border-blue-300 bg-blue-50 text-blue-800",
  },
  not_started: {
    label: "Not started",
    dot: "bg-zinc-300",
    bar: "bg-zinc-200",
    badge: "border-border bg-background text-zinc-700",
  },
  failed: {
    label: "Failed",
    dot: "bg-red-600",
    bar: "bg-red-600",
    badge: "border-red-300 bg-red-50 text-red-800",
  },
};

export function statusLabel(status: Status): string {
  return STATUS_STYLES[status].label;
}

/** A coloured dot. Screen readers hear the status unless `decorative` (text nearby says it). */
export function StatusDot({
  status,
  decorative = false,
  className,
}: {
  status: Status;
  decorative?: boolean;
  className?: string;
}) {
  const style = STATUS_STYLES[status];
  return (
    <span
      className={cn("inline-block size-2 shrink-0 rounded-full", style.dot, className)}
      {...(decorative ? { "aria-hidden": true } : { role: "img", "aria-label": style.label })}
    />
  );
}

/** A thin bar segment in a status colour, for stage progress. */
export function StatusBar({
  status,
  className,
  style,
}: {
  status: Status;
  className?: string;
  style?: React.CSSProperties;
}) {
  return (
    <span
      aria-hidden
      className={cn("block h-1.5 rounded-full", STATUS_STYLES[status].bar, className)}
      style={style}
    />
  );
}

export function StatusBadge({ status, children }: { status: Status; children?: React.ReactNode }) {
  return (
    <Badge variant="outline" className={STATUS_STYLES[status].badge}>
      {children ?? STATUS_STYLES[status].label}
    </Badge>
  );
}
