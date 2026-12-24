import type { Metadata } from "next";

import { NewTopicForm } from "@/app/(studio)/topics/new-topic-form";
import { TopicsBrowser } from "@/app/(studio)/topics/topics-browser";
import { topics } from "@/lib/mock";

export const metadata: Metadata = { title: "Topics · Zais" };

export default function TopicsPage() {
  return (
    <TopicsBrowser topics={topics}>
      <NewTopicForm analyzingHref={`/topics/${topics[0].id}/analyzing`} />
    </TopicsBrowser>
  );
}
