import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

/** Same layout as the research page, so nothing shifts when it loads. */
export function ResearchSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading research" className="flex flex-col gap-5">
      <div className="flex flex-col gap-3.5">
        <Skeleton className="h-5 w-64 max-w-full" />
        <Skeleton className="h-9 w-72 max-w-full" />
        <Skeleton className="h-5 w-[28rem] max-w-full" />
      </div>
      {[0, 1].map((card) => (
        <Card key={card}>
          <CardHeader>
            <Skeleton className="h-5 w-80 max-w-full" />
          </CardHeader>
          <CardContent className="gap-3">
            {[0, 1, 2].map((row) => (
              <Skeleton key={row} className="h-12 w-full" />
            ))}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
