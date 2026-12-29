"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  type EditorScene,
  ScriptEditor,
} from "@/app/(studio)/topics/[topicId]/videos/[videoId]/script/script-editor";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import type { JobDetail, SceneOut, ScriptView } from "@/lib/api";
import { jobState, useJobEvents } from "@/lib/job-events";
import { saveScene, useScriptCommands } from "@/lib/script-commands";

export function editorScene(scene: SceneOut): EditorScene {
  return {
    id: scene.id,
    position: scene.position,
    title: scene.title,
    narration: scene.narration,
    visual: scene.visual,
    claims: scene.claims.map((claim) => ({
      text: claim.text,
      source: { title: claim.source_title, url: claim.source_url },
    })),
    flaggedSentences: scene.flagged_sentences,
  };
}

/**
 * A video's real script, in whatever state it is: not written yet, being written (live),
 * waiting for review, or approved. Edits save as you go in review and after approval.
 * `kind`: a short, a long video that may still ask for shorts with its script, or one that has
 * them already.
 */
export function ScriptReview({
  script,
  job,
  kind,
}: {
  script: ScriptView;
  job: JobDetail | null;
  kind: VideoKind;
}) {
  const videoId = script.video_id;
  if (script.status === "running" && job) return <Writing job={job} kind={kind} />;
  if (script.status === "not_started" || script.status === "failed") {
    return (
      <NoScript
        videoId={videoId}
        error={script.status === "failed" ? script.job?.error : null}
        kind={kind}
      />
    );
  }
  if (script.scenes.length === 0) return null;

  const flagged = script.scenes.reduce((total, scene) => total + scene.flagged_sentences.length, 0);
  return (
    <>
      {script.in_review ? (
        <p role="status" className="text-[13px] text-muted-foreground">
          Waiting for your review · edits save as you go
          {flagged > 0 && ` · ${flagged} sentence${flagged === 1 ? "" : "s"} without a source`}
          {script.review_note && ` · ${script.review_note}`}
        </p>
      ) : (
        script.can_edit && (
          <p role="status" className="text-[13px] text-muted-foreground">
            Approved · editing a scene&apos;s narration marks only that scene&apos;s voiceover clip
            to regenerate
          </p>
        )
      )}
      <ScriptEditor
        key={script.job?.id}
        scenes={script.scenes.map(editorScene)}
        readOnly={!script.can_edit}
        onSave={script.can_edit ? (sceneId, edit) => saveScene(videoId, sceneId, edit) : undefined}
      />
    </>
  );
}

/** What a video's script is written as, and whether it may still ask for shorts. */
/** A short made from a long video, a shorts-only topic's short, or a long video (that may have
 * its shorts already). */
export type VideoKind = "short" | "stand-alone-short" | "long" | "long-with-shorts";

const HOW_IT_IS_WRITTEN: Record<Exclude<VideoKind, "long-with-shorts">, string> = {
  long: "Zais writes the script from the topic's research pack, one outline section at a time, then waits for your review.",
  short:
    "Zais writes the short from its moment in the long video: 2 to 4 scenes that open on the hook, up to 60 seconds, then waits for your review.",
  "stand-alone-short":
    "Zais writes the short from the topic's research pack: 2 to 4 scenes that open on the hook and land one idea, up to 60 seconds, then waits for your review.",
};

function NoScript({
  videoId,
  error,
  kind,
}: {
  videoId: string;
  error?: string | null;
  kind: VideoKind;
}) {
  const canWriteShorts = kind === "long";
  const router = useRouter();
  const commands = useScriptCommands(videoId);
  const [failure, setFailure] = useState<string | null>(null);
  const [withShorts, setWithShorts] = useState(false);

  async function write() {
    const problem = await commands.write(canWriteShorts && withShorts);
    setFailure(problem);
    if (!problem) router.refresh();
  }

  return (
    <Card className="max-w-xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{error ? "Writing the script failed" : "No script yet"}</h2>
        </CardTitle>
        <CardDescription>
          {error ?? HOW_IT_IS_WRITTEN[kind === "long-with-shorts" ? "long" : kind]}
        </CardDescription>
      </CardHeader>
      <CardContent className="gap-3">
        {canWriteShorts && (
          <div className="flex items-start gap-2.5">
            <Checkbox
              id="write-shorts"
              checked={withShorts}
              onCheckedChange={(checked) => setWithShorts(checked === true)}
              aria-describedby="write-shorts-detail"
              className="mt-0.5"
            />
            <div className="flex flex-col gap-1">
              <Label htmlFor="write-shorts">Also write shorts</Label>
              <p id="write-shorts-detail" className="text-[13px] text-muted-foreground">
                Claude picks up to 3 moments from the script and writes each as a 9:16 short of
                up to 60 seconds, with its own script to review.
              </p>
            </div>
          </div>
        )}
        <Button className="self-start" disabled={commands.isPending} onClick={write}>
          {error ? "Try again" : "Write script"}
        </Button>
        {failure && (
          <p role="alert" className="text-sm text-destructive">
            {failure}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

const WRITING: Record<Exclude<VideoKind, "long-with-shorts">, string> = {
  long: "One outline section at a time, then a check that every fact has a source.",
  short: "From its moment, then a check that every fact has a source.",
  "stand-alone-short": "From the research pack, then a check that every fact has a source.",
};

/** Live progress while the script is written; the page reloads when it's ready for review. */
function Writing({ job, kind }: { job: JobDetail; kind: VideoKind }) {
  const isShort = kind === "short" || kind === "stand-alone-short";
  const router = useRouter();
  const records = useJobEvents(job);
  const state = jobState(records);
  const progress = records.reduce(
    (value, record) => (record.event.type === "progress" ? record.event.value : value),
    job.progress
  );
  const logs = records.flatMap((record) => (record.event.type === "log" ? [record.event.title] : []));

  useEffect(() => {
    if (state.status !== "running" && state.status !== "not_started") router.refresh();
  }, [state.status, router]);

  return (
    <Card className="max-w-2xl">
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>{isShort ? "Writing the short" : "Writing the script"}</h2>
        </CardTitle>
        <CardDescription>
          {WRITING[kind === "long-with-shorts" ? "long" : kind]}{" "}
          You can leave this page; it waits for your review when it&apos;s done.
        </CardDescription>
      </CardHeader>
      <CardContent className="gap-3">
        <Progress value={Math.round(progress * 100)} aria-label="Script progress" />
        <ol role="log" aria-live="polite" className="flex flex-col gap-1 text-[13px]">
          {logs.slice(-6).map((title, index) => (
            <li key={`${index}-${title}`} className="text-muted-foreground">
              {title}
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
