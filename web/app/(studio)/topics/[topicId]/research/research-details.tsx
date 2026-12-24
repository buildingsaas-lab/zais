import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { Unavailable } from "@/app/(studio)/unavailable";
import { Badge } from "@/components/ui/badge";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  getResearch,
  getTopic,
  type ResearchFact,
  type ResearchSource,
  type Verdict,
} from "@/lib/api";

const VERDICTS: Record<Verdict, { label: string; variant: "secondary" | "destructive" | "outline" }> =
  {
    supported: { label: "Supported", variant: "secondary" },
    disputed: { label: "Disputed", variant: "destructive" },
    unsourced: { label: "Unsourced", variant: "outline" },
  };

const KINDS: Record<ResearchSource["kind"], string> = {
  web: "Web",
  docs: "Docs",
  github: "GitHub",
  paper: "Paper",
};

/** Reads the topic id from the URL, so it renders inside the page's Suspense boundary. */
export async function ResearchDetails({
  params,
}: Pick<PageProps<"/topics/[topicId]/research">, "params">) {
  const { topicId } = await params;
  await connection();
  const [topic, research] = await Promise.all([getTopic(topicId), getResearch(topicId)]);
  if (topic.error === "not_found" || research.error === "not_found") notFound();
  if (topic.error || research.error) return <Unavailable what="this research pack" />;

  const pack = research.data;
  const sources = new Map(pack.sources.map((source) => [source.id, source]));
  const flagged = pack.facts.filter((fact) => fact.verdict !== "supported").length;

  return (
    <>
      <header className="flex flex-col gap-3.5">
        <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink asChild>
                <Link href="/topics">Topics</Link>
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink asChild>
                <Link href={`/topics/${topicId}`}>{topic.data.title}</Link>
              </BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage>Research</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight">Research pack</h1>
          <p className="mt-1 text-muted-foreground">
            {pack.facts.length} facts · {pack.sources.length} sources · {flagged} flagged
            {pack.fact_check_note && ` · ${pack.fact_check_note}`}
          </p>
        </div>
      </header>

      {pack.facts.length === 0 ? (
        <p className="text-muted-foreground">
          No research yet. It runs as part of the topic analysis.
        </p>
      ) : (
        byQuestion(pack.facts).map(([question, facts]) => (
          <Card key={question}>
            <CardHeader>
              <CardDescription>{KINDS[facts[0].kind]}</CardDescription>
              <CardTitle className="text-base font-semibold">
                <h2>{question}</h2>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="flex flex-col divide-y">
                {facts.map((fact) => (
                  <FactRow
                    key={fact.id}
                    fact={fact}
                    source={fact.source_id ? sources.get(fact.source_id) : undefined}
                  />
                ))}
              </ul>
            </CardContent>
          </Card>
        ))
      )}

      {pack.sources.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base font-semibold">
              <h2>Sources</h2>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col gap-2 text-[13px]">
              {pack.sources.map((source) => (
                <li key={source.id} className="flex items-baseline gap-2">
                  <Badge variant="outline">{KINDS[source.kind]}</Badge>
                  <SourceLink source={source} />
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
    </>
  );
}

/** Facts grouped by the research question they answer, in the order they were found. */
function byQuestion(facts: ResearchFact[]): [string, ResearchFact[]][] {
  const groups = new Map<string, ResearchFact[]>();
  for (const fact of facts) groups.set(fact.question, [...(groups.get(fact.question) ?? []), fact]);
  return [...groups];
}

function FactRow({ fact, source }: { fact: ResearchFact; source?: ResearchSource }) {
  const verdict = VERDICTS[fact.verdict];
  return (
    <li className="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 flex-1">{fact.claim}</p>
        <Badge variant={verdict.variant}>{verdict.label}</Badge>
      </div>
      <p className="text-[13px] text-muted-foreground">
        {fact.verdict_reason}
        {fact.check_round > 1 && " · checked again in round 2"}
      </p>
      {source ? (
        <SourceLink source={source} />
      ) : (
        <p className="text-[13px] text-muted-foreground">No source</p>
      )}
    </li>
  );
}

function SourceLink({ source }: { source: ResearchSource }) {
  return (
    <a
      href={source.url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex min-w-0 items-center gap-1 text-[13px] underline-offset-4 hover:underline"
    >
      <span className="truncate">{source.title}</span>
      <ExternalLink aria-hidden className="size-3 shrink-0" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}
