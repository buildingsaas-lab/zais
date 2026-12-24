import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { NewTopicForm } from "@/app/(studio)/topics/new-topic-form";
import { Unavailable } from "@/app/(studio)/unavailable";
import { sampleCard, savedCard } from "@/app/(studio)/topics/topic-card";
import { TopicsBrowser } from "@/app/(studio)/topics/topics-browser";
import { listTopics } from "@/lib/api";
import { topics as sampleTopics } from "@/lib/mock";

export const metadata: Metadata = { title: "Topics · Zais" };

const samples = sampleTopics.map(sampleCard);

/** Shows the samples straight away; your saved topics join them once the API answers. */
export default function TopicsPage() {
  return (
    <Suspense
      fallback={
        <TopicsBrowser topics={samples}>
          <NewTopicForm />
        </TopicsBrowser>
      }
    >
      <AllTopics />
    </Suspense>
  );
}

async function AllTopics() {
  await connection();
  const saved = await listTopics();
  return (
    <TopicsBrowser topics={[...(saved.data ?? []).map(savedCard), ...samples]}>
      {saved.error && <Unavailable what="your saved topics" />}
      <NewTopicForm />
    </TopicsBrowser>
  );
}
