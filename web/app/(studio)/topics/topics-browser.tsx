"use client";

import { Search } from "lucide-react";
import { useState } from "react";

import { TopicCard } from "@/app/(studio)/topics/topic-card";
import { Input } from "@/components/ui/input";
import type { MockTopic } from "@/lib/mock";

/** The Topics page: header with search, the new-topic form (children), then the topic grid. */
export function TopicsBrowser({
  topics,
  children,
}: {
  topics: MockTopic[];
  children: React.ReactNode;
}) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const shown = needle
    ? topics.filter((topic) => topic.title.toLowerCase().includes(needle))
    : topics;

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight">Topics</h1>
          <p className="mt-1 text-muted-foreground">
            Each topic holds its research and the videos made from it.
          </p>
        </div>
        <div className="relative w-full sm:max-w-64">
          <Search
            aria-hidden
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            type="search"
            aria-label="Search topics"
            placeholder="Search topics"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="pl-8"
          />
        </div>
      </header>

      {children}

      <section aria-label="All topics">
        {shown.length > 0 ? (
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(20rem,100%),1fr))] gap-5">
            {shown.map((topic) => (
              <li key={topic.id} className="flex flex-col *:flex-1">
                <TopicCard topic={topic} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="py-10 text-center text-muted-foreground" role="status">
            No topics match “{query.trim()}”.
          </p>
        )}
      </section>
    </>
  );
}
