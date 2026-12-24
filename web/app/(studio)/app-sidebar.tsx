import { Plus } from "lucide-react";
import Link from "next/link";
import { connection } from "next/server";
import { Suspense } from "react";

import { ApiStatus, ApiStatusFallback } from "@/app/(studio)/api-status";
import { type NavTopic, NavLinks, TopicTree } from "@/app/(studio)/sidebar-nav";
import { Button } from "@/components/ui/button";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarHeader,
  SidebarSeparator,
} from "@/components/ui/sidebar";
import { listTopics } from "@/lib/api";
import { topics as sampleTopics } from "@/lib/mock";
import { videoHref, videoPath, videoProgress } from "@/lib/video-progress";

function sampleNavTopics(): NavTopic[] {
  return sampleTopics.map((topic) => ({
    id: topic.id,
    title: topic.title,
    href: `/topics/${topic.id}`,
    videos: topic.videos.map((video) => ({
      id: video.id,
      label: `Ep ${video.episode} · ${video.title}`,
      status: videoProgress(video).status,
      href: videoHref(topic.id, video.id, videoProgress(video).stage),
      basePath: videoPath(topic.id, video.id),
    })),
  }));
}

/** Your topics from the API (newest first), then the samples. Samples only if the API is down. */
async function AllTopicsTree() {
  await connection();
  const saved = await listTopics();
  const yours: NavTopic[] = (saved.data ?? []).map((topic) => ({
    id: topic.id,
    title: topic.title,
    href: `/topics/${topic.id}`,
    // Listed once videos have their own pages (M6); until then, only counted.
    videos: [],
    videoCount: topic.video_count,
  }));
  return <TopicTree topics={[...yours, ...sampleNavTopics()]} />;
}

/** Studio sidebar. At phone width it stacks above the page, as in the design. */
export function AppSidebar() {
  return (
    <Sidebar
      collapsible="none"
      className="w-full border-b md:sticky md:top-0 md:h-svh md:w-(--sidebar-width) md:border-r md:border-b-0"
    >
      <SidebarHeader className="gap-3 px-3 pt-5">
        <Link href="/topics" className="flex items-center gap-2.5 px-2">
          <span
            aria-hidden
            className="flex size-7 items-center justify-center rounded-md bg-primary text-[13px] font-bold text-primary-foreground"
          >
            Z
          </span>
          <span>
            <span className="block font-semibold">Zais</span>
            <span className="block text-xs text-muted-foreground">Building SaaS</span>
          </span>
        </Link>
        <Button variant="outline" asChild>
          <Link href="/topics#new">
            <Plus />
            New topic
          </Link>
        </Button>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup className="pb-0">
          <NavLinks links={[{ label: "All topics", href: "/topics" }]} />
        </SidebarGroup>
        <Suspense fallback={<TopicTree topics={sampleNavTopics()} />}>
          <AllTopicsTree />
        </Suspense>
      </SidebarContent>
      <SidebarFooter>
        <SidebarSeparator className="mx-0" />
        <NavLinks
          links={[
            { label: "Voice + style", href: "/settings/voice" },
            { label: "Settings", href: "/settings" },
          ]}
        />
        <div className="px-2 pt-1">
          <Suspense fallback={<ApiStatusFallback />}>
            <ApiStatus />
          </Suspense>
        </div>
      </SidebarFooter>
    </Sidebar>
  );
}
