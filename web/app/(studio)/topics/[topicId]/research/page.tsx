import type { Metadata } from "next";
import { Suspense } from "react";

import { ResearchDetails } from "@/app/(studio)/topics/[topicId]/research/research-details";
import { ResearchSkeleton } from "@/app/(studio)/topics/[topicId]/research/research-skeleton";

export const metadata: Metadata = { title: "Research · Zais" };

export default function ResearchPage({ params }: PageProps<"/topics/[topicId]/research">) {
  return (
    <Suspense fallback={<ResearchSkeleton />}>
      <ResearchDetails params={params} />
    </Suspense>
  );
}
