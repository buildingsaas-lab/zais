import { Progress } from "@/components/ui/progress";
import type { DecisionSignal } from "@/lib/api";

/** The rubric behind the single-video-or-series call: one score bar per criterion. */
export function DecisionSignals({ signals }: { signals: DecisionSignal[] }) {
  return (
    <ul className="flex flex-col gap-3">
      {signals.map((signal) => (
        <li key={signal.name} className="flex flex-col gap-1.5">
          <div className="flex justify-between gap-3 text-[13px]">
            <span className="font-medium">{signal.name}</span>
            <span className="text-muted-foreground">{signal.value}</span>
          </div>
          <Progress
            value={Math.round(signal.score * 100)}
            aria-label={`${signal.name}: ${signal.value}, score ${signal.score.toFixed(2)}`}
          />
        </li>
      ))}
    </ul>
  );
}
