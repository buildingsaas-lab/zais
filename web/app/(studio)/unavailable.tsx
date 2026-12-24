import { RetryButton } from "@/app/(studio)/retry-button";

/** The API didn't answer: say what couldn't load ("this topic"), and offer a retry. */
export function Unavailable({ what }: { what: string }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3">
      <p className="text-muted-foreground">
        Couldn&apos;t load {what}: the API isn&apos;t answering.
      </p>
      <RetryButton />
    </div>
  );
}
