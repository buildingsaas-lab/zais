import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { AnalysisView } from "@/app/(studio)/topics/[topicId]/analyzing/analysis-view";
import { RetryButton } from "@/app/(studio)/retry-button";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Skeleton } from "@/components/ui/skeleton";
import { getJob, getTopic } from "@/lib/api";

export const metadata: Metadata = { title: "Analyzing · Zais" };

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
  await connection();
  const topic = await getTopic(topicId);
  if (topic.error === "not_found") notFound();
  if (topic.error) return <Unavailable />;

  const jobId = topic.data.analysis_job_id;
  if (!jobId) {
    return <p className="text-muted-foreground">This topic hasn&apos;t been analyzed yet.</p>;
  }
  const job = await getJob(jobId);
  if (job.error) return <Unavailable />;
  return <AnalysisView topicId={topic.data.id} topicTitle={topic.data.title} job={job.data} />;
}

function Unavailable() {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3">
      <p className="text-muted-foreground">
        Couldn&apos;t load this analysis: the API isn&apos;t answering.
      </p>
      <RetryButton />
    </div>
  );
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
