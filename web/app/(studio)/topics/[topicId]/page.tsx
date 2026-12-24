import type { Metadata } from "next";
import { Suspense } from "react";

import { TopicDetails } from "@/app/(studio)/topics/[topicId]/topic-details";
import { TopicSkeleton } from "@/app/(studio)/topics/[topicId]/topic-skeleton";
import { getTopic, topics } from "@/lib/mock";

export function generateStaticParams() {
  return topics.map((topic) => ({ topicId: topic.id }));
}

export async function generateMetadata({
  params,
}: PageProps<"/topics/[topicId]">): Promise<Metadata> {
  const { topicId } = await params;
  return { title: `${getTopic(topicId)?.title ?? "Topic"} · Zais` };
}

export default function TopicPage({ params }: PageProps<"/topics/[topicId]">) {
  return (
    <Suspense fallback={<TopicSkeleton />}>
      <TopicDetails params={params} />
    </Suspense>
  );
}
