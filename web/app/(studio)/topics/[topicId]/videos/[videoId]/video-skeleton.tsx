import { Skeleton } from "@/components/ui/skeleton";

/** Loading state for a video stage page: header, tabs and a content block. */
export function VideoSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading video" className="flex flex-col gap-3.5">
      <Skeleton className="h-5 w-72 max-w-full" />
      <Skeleton className="h-8 w-[32rem] max-w-full" />
      <Skeleton className="h-5 w-80 max-w-full" />
      <Skeleton className="h-10 w-96 max-w-full" />
      <Skeleton className="mt-2 h-96 w-full" />
    </div>
  );
}
