"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { RenderScene, SceneDesign, SceneVisualPlan } from "@/lib/api";
import { useRenderCommands } from "@/lib/render-commands";

export const DESIGNS: Record<SceneDesign, string> = {
  title: "Title card",
  points: "Key points",
  code: "Code, typed out",
  code_focus: "Code with focus lines",
  diff: "Code change",
  flow: "Flowchart",
  chart: "Chart",
};

const LANGUAGES: Record<SceneVisualPlan["language"], string> = {
  python: "Python",
  typescript: "TypeScript",
  bash: "Shell",
  text: "Plain text",
};

/** The design a scene starts from when it has no plan: what the script writer asked for. */
const FROM_SUGGESTED: Record<RenderScene["suggested"], SceneDesign> = {
  title_card: "title",
  code: "code",
  diagram: "flow",
  chart: "points", // a chart needs numbers from the facts, so the planner makes those
  screen: "title",
};

const EDGE = /^\s*(\d+)\s*(?:->|→|>)\s*(\d+)\s*(?::\s*(.*))?$/;

/** The plan as the form edits it: lists as one item per line. */
type Draft = {
  design: SceneDesign;
  emphasis: string;
  points: string;
  language: SceneVisualPlan["language"];
  code: string;
  codeBefore: string;
  focus: string;
  nodes: string;
  edges: string;
  unit: string;
};

function toDraft(scene: RenderScene): Draft {
  const plan = scene.plan;
  return {
    design: plan?.design ?? FROM_SUGGESTED[scene.suggested],
    emphasis: plan?.emphasis ?? "",
    points: (plan?.points ?? []).join("\n"),
    language: plan?.language ?? "python",
    code: (plan?.code ?? []).join("\n"),
    codeBefore: (plan?.code_before ?? []).join("\n"),
    focus: (plan?.focus ?? []).join(", "),
    nodes: (plan?.nodes ?? []).join("\n"),
    edges: (plan?.edges ?? [])
      .map((edge) => `${edge.source} → ${edge.target}${edge.label ? `: ${edge.label}` : ""}`)
      .join("\n"),
    unit: plan?.unit ?? "",
  };
}

const lines = (text: string) =>
  text
    .split("\n")
    .map((line) => line.trimEnd())
    .filter((line) => line.trim());

/** Code keeps its indentation and inner blank lines; only blank lines at the ends go. */
function codeLines(text: string): string[] {
  const all = text.split("\n").map((line) => line.trimEnd());
  while (all.length > 0 && !all[0]?.trim()) all.shift();
  while (all.length > 0 && !all[all.length - 1]?.trim()) all.pop();
  return all;
}

function toPlan(draft: Draft, scene: RenderScene): SceneVisualPlan | string {
  const edges = [];
  for (const line of lines(draft.edges)) {
    const found = EDGE.exec(line);
    if (!found) return `Write each arrow as "1 → 2" or "1 → 2: label", not "${line.trim()}".`;
    edges.push({ source: Number(found[1]), target: Number(found[2]), label: found[3]?.trim() ?? "" });
  }
  const focus = draft.focus
    .split(/[\s,]+/)
    .filter(Boolean)
    .map(Number);
  if (focus.some((line) => !Number.isInteger(line) || line < 1)) {
    return "Focus lines are line numbers, like 2, 5.";
  }
  return {
    design: draft.design,
    emphasis: draft.emphasis.trim(),
    points: lines(draft.points).map((point) => point.trim()),
    language: draft.language,
    code: codeLines(draft.code),
    code_before: codeLines(draft.codeBefore),
    focus,
    nodes: lines(draft.nodes).map((node) => node.trim()),
    edges,
    bars: scene.plan?.bars ?? [],
    unit: draft.unit.trim(),
    text_scale: scene.plan?.text_scale ?? 1,
  };
}

/** Review a scene's plan: change what it shows, or switch it to another design. Saving checks
 * it against the same rules as the planner, and marks it current for the narration. */
export function ScenePlanEditor({
  videoId,
  scene,
  isBusy,
}: {
  videoId: string;
  scene: RenderScene;
  isBusy: boolean;
}) {
  const router = useRouter();
  const commands = useRenderCommands(videoId);
  const [draft, setDraft] = useState(() => toDraft(scene));
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const isChanged = JSON.stringify(draft) !== JSON.stringify(toDraft(scene));
  const canSave = isChanged || scene.plan_state !== "ready";

  function set<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function save() {
    const plan = toPlan(draft, scene);
    if (typeof plan === "string") return setError(plan);
    const failure = await commands.saveVisual(scene.scene_id, plan);
    setError(failure);
    if (!failure) router.refresh();
  }

  const isCode = draft.design === "code" || draft.design === "code_focus" || draft.design === "diff";
  const field = (name: string) => `${id}-${name}`;

  return (
    <section aria-labelledby={field("heading")} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={field("heading")} className="font-semibold">
          What scene {scene.position} shows
        </h3>
        <PlanNote scene={scene} />
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor={field("design")}>Design</Label>
        <Select value={draft.design} onValueChange={(value) => set("design", value as SceneDesign)}>
          <SelectTrigger id={field("design")} className="w-full sm:w-64">
            <SelectValue>{DESIGNS[draft.design]}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {Object.entries(DESIGNS).map(([key, label]) => (
              <SelectItem key={key} value={key} disabled={key === "chart" && !scene.plan?.bars?.length}>
                {label}
                {key === "chart" && !scene.plan?.bars?.length && " (needs numbers from the facts)"}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {draft.design === "title" && (
        <TextField
          id={field("emphasis")}
          label="Word in the accent colour"
          hint={`One word of the headline: “${scene.headline}”`}
          value={draft.emphasis}
          onChange={(value) => set("emphasis", value)}
        />
      )}
      {draft.design === "points" && (
        <LinesField
          id={field("points")}
          label="Points"
          hint="2 to 4, one per line, up to 60 characters each"
          rows={4}
          value={draft.points}
          onChange={(value) => set("points", value)}
        />
      )}
      {isCode && (
        <>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={field("language")}>Language</Label>
            <Select
              value={draft.language}
              onValueChange={(value) => set("language", value as SceneVisualPlan["language"])}
            >
              <SelectTrigger id={field("language")} className="w-full sm:w-48">
                <SelectValue>{LANGUAGES[draft.language]}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {Object.entries(LANGUAGES).map(([key, label]) => (
                  <SelectItem key={key} value={key}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {draft.design === "diff" && (
            <LinesField
              id={field("before")}
              label="Code before the change"
              hint="Up to 14 lines of up to 64 characters"
              rows={6}
              mono
              value={draft.codeBefore}
              onChange={(value) => set("codeBefore", value)}
            />
          )}
          <LinesField
            id={field("code")}
            label={draft.design === "diff" ? "Code after the change" : "Code"}
            hint="Up to 14 lines of up to 64 characters"
            rows={8}
            mono
            value={draft.code}
            onChange={(value) => set("code", value)}
          />
          {draft.design === "code_focus" && (
            <TextField
              id={field("focus")}
              label="Lines to focus on"
              hint="Up to 3 line numbers, in the order the narration explains them, like 2, 5"
              value={draft.focus}
              onChange={(value) => set("focus", value)}
            />
          )}
        </>
      )}
      {draft.design === "flow" && (
        <div className="grid gap-3 sm:grid-cols-2">
          <LinesField
            id={field("nodes")}
            label="Steps"
            hint="2 to 6, one per line, up to 24 characters"
            rows={5}
            value={draft.nodes}
            onChange={(value) => set("nodes", value)}
          />
          <LinesField
            id={field("edges")}
            label="Arrows"
            hint="By step number, like 1 → 2 or 3 → 1: retry"
            rows={5}
            mono
            value={draft.edges}
            onChange={(value) => set("edges", value)}
          />
        </div>
      )}
      {draft.design === "chart" && (
        <div className="flex flex-col gap-3">
          <ul className="flex flex-col gap-1 text-[13px]" aria-label="Chart values">
            {(scene.plan?.bars ?? []).map((bar) => (
              <li key={bar.label} className="flex justify-between gap-3">
                <span>{bar.label}</span>
                <span className="font-mono">{bar.value}</span>
              </li>
            ))}
          </ul>
          <p className="text-[13px] text-muted-foreground">
            Values come from the scene&apos;s facts, each with its source, so they can&apos;t be
            typed in here.
          </p>
          <TextField
            id={field("unit")}
            label="Unit"
            hint="What the values count, like ms or stars"
            value={draft.unit}
            onChange={(value) => set("unit", value)}
          />
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={save} disabled={!canSave || commands.isPending || isBusy}>
          {commands.isPending ? "Saving…" : scene.plan ? "Save plan" : "Save as the plan"}
        </Button>
        {isChanged && (
          <Button
            variant="outline"
            onClick={() => {
              setDraft(toDraft(scene));
              setError(null);
            }}
          >
            Undo changes
          </Button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  );
}

function PlanNote({ scene }: { scene: RenderScene }) {
  const scale = scene.plan?.text_scale ?? 1;
  const note =
    scene.plan_state === "missing"
      ? "Not planned yet"
      : scene.plan_state === "stale"
        ? "The narration changed since this plan: save it as it is, or plan again"
        : scale < 1
          ? `Text at ${Math.round(scale * 100)}%: the critic made it smaller to fit`
          : null;
  return note ? <p className="text-[13px] text-muted-foreground">{note}</p> : null;
}

function TextField({
  id,
  label,
  hint,
  value,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} value={value} onChange={(event) => onChange(event.target.value)} aria-describedby={`${id}-hint`} />
      <p id={`${id}-hint`} className="text-xs text-muted-foreground">
        {hint}
      </p>
    </div>
  );
}

function LinesField({
  id,
  label,
  hint,
  rows,
  mono = false,
  value,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  rows: number;
  mono?: boolean;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Textarea
        id={id}
        rows={rows}
        value={value}
        spellCheck={!mono}
        onChange={(event) => onChange(event.target.value)}
        aria-describedby={`${id}-hint`}
        className={mono ? "font-mono text-[13px]" : undefined}
      />
      <p id={`${id}-hint`} className="text-xs text-muted-foreground">
        {hint}
      </p>
    </div>
  );
}
