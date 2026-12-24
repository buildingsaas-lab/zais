"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState } from "react";

import { StatusDot } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import {
  SidebarGroup,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
} from "@/components/ui/sidebar";
import type { Status } from "@/lib/api";

export type NavVideo = {
  id: string;
  label: string;
  status: Status;
  /** The video's current stage page. */
  href: string;
  /** `/topics/{topicId}/videos/{videoId}`: every stage page of the video starts with it. */
  basePath: string;
};
export type NavTopic = {
  id: string;
  title: string;
  href: string;
  videos: NavVideo[];
  /** When the videos can't be listed yet (they have no pages): just how many there are. */
  videoCount?: number;
};
export type NavLink = { label: string; href: string };

// The current path is request data: each list is prerendered with nothing active (the Suspense
// fallback), then shows the active link once the path is known.

/** Plain links (All topics, Voice + style, Settings), marked active by the current path. */
export function NavLinks({ links }: { links: NavLink[] }) {
  return (
    <Suspense fallback={<NavLinkList links={links} pathname={null} />}>
      <CurrentNavLinks links={links} />
    </Suspense>
  );
}

function CurrentNavLinks({ links }: { links: NavLink[] }) {
  return <NavLinkList links={links} pathname={usePathname()} />;
}

function NavLinkList({ links, pathname }: { links: NavLink[]; pathname: string | null }) {
  return (
    <SidebarMenu>
      {links.map((link) => {
        const isActive = pathname === link.href;
        return (
          <SidebarMenuItem key={link.href}>
            <SidebarMenuButton asChild isActive={isActive}>
              <Link href={link.href} aria-current={isActive ? "page" : undefined}>
                {link.label}
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        );
      })}
    </SidebarMenu>
  );
}

/** Topics with their videos nested under them; the topic you're in starts open. */
export function TopicTree({ topics }: { topics: NavTopic[] }) {
  return (
    <Suspense fallback={<TopicTreeList topics={topics} pathname={null} />}>
      <CurrentTopicTree topics={topics} />
    </Suspense>
  );
}

function CurrentTopicTree({ topics }: { topics: NavTopic[] }) {
  return <TopicTreeList topics={topics} pathname={usePathname()} />;
}

function TopicTreeList({ topics, pathname }: { topics: NavTopic[]; pathname: string | null }) {
  return (
    <SidebarGroup>
      <SidebarGroupLabel>Topics</SidebarGroupLabel>
      <SidebarMenu>
        {topics.map((topic) => (
          <TopicTreeItem key={topic.id} topic={topic} pathname={pathname} />
        ))}
      </SidebarMenu>
    </SidebarGroup>
  );
}

function TopicTreeItem({ topic, pathname }: { topic: NavTopic; pathname: string | null }) {
  const isInTopic =
    pathname !== null && (pathname === topic.href || pathname.startsWith(`${topic.href}/`));
  const [open, setOpen] = useState(isInTopic);

  // Open the topic when you navigate into it (React's "adjust state on prop change" pattern).
  const [wasInTopic, setWasInTopic] = useState(isInTopic);
  if (isInTopic !== wasInTopic) {
    setWasInTopic(isInTopic);
    if (isInTopic) setOpen(true);
  }

  const isActive = pathname === topic.href;
  return (
    <Collapsible asChild open={open} onOpenChange={setOpen}>
      <SidebarMenuItem>
        <div className="flex items-center gap-0.5">
          {topic.videos.length > 0 ? (
            <CollapsibleTrigger asChild>
              <Button
                variant="ghost"
                size="icon-xs"
                className="text-zinc-500"
                aria-label={`${open ? "Hide" : "Show"} videos in ${topic.title}`}
              >
                <ChevronRight className={open ? "rotate-90 transition-transform" : "transition-transform"} />
              </Button>
            </CollapsibleTrigger>
          ) : (
            // Nothing to open yet; keeps the title lined up with the others.
            <span aria-hidden className="size-6 shrink-0" />
          )}
          <SidebarMenuButton asChild isActive={isActive} className="min-w-0 flex-1">
            <Link href={topic.href} aria-current={isActive ? "page" : undefined}>
              <span className="min-w-0 flex-1 truncate">{topic.title}</span>
              <span className="text-xs font-normal text-muted-foreground">
                <span className="sr-only">Videos: </span>
                {topic.videoCount ?? topic.videos.length}
              </span>
            </Link>
          </SidebarMenuButton>
        </div>
        {topic.videos.length > 0 && (
          <CollapsibleContent>
            <SidebarMenuSub>
              {topic.videos.map((video) => {
                const isVideoActive = pathname?.startsWith(`${video.basePath}/`) ?? false;
                return (
                  <SidebarMenuSubItem key={video.id}>
                    <SidebarMenuSubButton asChild isActive={isVideoActive}>
                      <Link href={video.href} aria-current={isVideoActive ? "page" : undefined}>
                        <StatusDot status={video.status} />
                        <span className="truncate">{video.label}</span>
                      </Link>
                    </SidebarMenuSubButton>
                  </SidebarMenuSubItem>
                );
              })}
            </SidebarMenuSub>
          </CollapsibleContent>
        )}
      </SidebarMenuItem>
    </Collapsible>
  );
}
