import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

/** Same layout as the topic page, so nothing shifts when it loads. */
export function TopicSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading topic" className="flex flex-col gap-5">
      <div className="flex flex-col gap-3.5">
        <Skeleton className="h-5 w-48" />
        <Skeleton className="h-9 w-80 max-w-full" />
        <Skeleton className="h-5 w-[28rem] max-w-full" />
      </div>
      <div className="flex flex-wrap items-start gap-5">
        <Card className="min-w-0 flex-[2_1_32rem]">
          <CardContent className="gap-4">
            {[0, 1, 2].map((row) => (
              <Skeleton key={row} className="h-14 w-full" />
            ))}
          </CardContent>
        </Card>
        <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-5">
          {[0, 1].map((card) => (
            <Card key={card}>
              <CardHeader>
                <Skeleton className="h-5 w-32" />
              </CardHeader>
              <CardContent>
                <Skeleton className="h-24 w-full" />
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
