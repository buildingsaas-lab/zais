import { RetryButton } from "@/app/retry-button";
import { getHealth } from "@/lib/api";

export async function ApiStatus() {
  const health = await getHealth();
  const isUp = health?.status === "ok";

  return (
    <div className="flex items-center justify-between gap-4">
      <p className="flex items-center gap-2 text-sm font-medium" role="status">
        <span
          aria-hidden
          className={`size-2 rounded-full ${isUp ? "bg-green-600" : "bg-red-600"}`}
        />
        {isUp ? "API is up" : "API is down"}
      </p>
      {!isUp && <RetryButton />}
    </div>
  );
}

export function ApiStatusFallback() {
  return (
    <p className="text-sm text-muted-foreground" role="status">
      Checking API…
    </p>
  );
}
