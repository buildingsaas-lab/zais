import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AnalysisView } from "@/app/(studio)/topics/[topicId]/analyzing/analysis-view";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Skeleton } from "@/components/ui/skeleton";
import { getTopic, topics } from "@/lib/mock";

export const metadata: Metadata = { title: "Analyzing · Zais" };

export function generateStaticParams() {
  return topics.map((topic) => ({ topicId: topic.id }));
}

export default function AnalyzingPage({ params }: PageProps<"/topics/[topicId]/analyzing">) {
  return (
    <>
      <Breadcrumb>
        <BreadcrumbList>
          <BreadcrumbItem>
            <BreadcrumbLink asChild>
              <Link href="/topics">Topics</Link>
            </BreadcrumbLink>
          </BreadcrumbItem>
          <BreadcrumbSeparator />
          <BreadcrumbItem>
            <BreadcrumbPage>New topic</BreadcrumbPage>
          </BreadcrumbItem>
        </BreadcrumbList>
      </Breadcrumb>
      <Suspense fallback={<AnalyzingSkeleton />}>
        <Analysis params={params} />
      </Suspense>
    </>
  );
}

async function Analysis({ params }: Pick<PageProps<"/topics/[topicId]/analyzing">, "params">) {
  const { topicId } = await params;
  const topic = getTopic(topicId);
  if (!topic) notFound();
  return <AnalysisView topicId={topic.id} topicTitle={topic.title} />;
}

function AnalyzingSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading analysis" className="flex flex-col gap-3.5">
      <Skeleton className="h-4 w-64" />
      <Skeleton className="h-9 w-80 max-w-full" />
      <Skeleton className="h-1.5 w-full" />
      <Skeleton className="h-96 w-full" />
    </div>
  );
}
