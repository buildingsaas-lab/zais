import { connection } from "next/server";

import { RetryButton } from "@/app/(studio)/retry-button";
import { getHealth } from "@/lib/api";

/** One line in the sidebar footer: whether the API answers. Checked on every request. */
export async function ApiStatus() {
  await connection();
  const health = await getHealth();
  const isUp = health?.status === "ok";

  return (
    <div className="flex min-h-7 items-center justify-between gap-2">
      <p className="flex items-center gap-2 text-xs text-muted-foreground" role="status">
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
    <p className="flex min-h-7 items-center text-xs text-muted-foreground" role="status">
      Checking API…
    </p>
  );
}
