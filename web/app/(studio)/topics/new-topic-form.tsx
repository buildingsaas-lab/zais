"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
import { api } from "@/lib/api";

/** What each length option sends: the middle of its range, which the analysis sizes videos by. */
const TARGET_LENGTHS = [
  { label: "10–15 min", minutes: 12 },
  { label: "20–30 min", minutes: 25 },
  { label: "45+ min", minutes: 45 },
];
const AUDIENCES = ["Beginners", "Intermediate devs", "Advanced"];
/** What the topic becomes: long videos (one, or a series), or only stand-alone 9:16 shorts. */
const MAKES = [
  { value: "videos", label: "YouTube video · 16:9" },
  { value: "shorts", label: "Shorts only · 9:16" },
] as const;
type Make = (typeof MAKES)[number]["value"];

/** New topic: saves it and starts its analysis, then opens the Analyzing screen. */
export function NewTopicForm() {
  const router = useRouter();
  const ids = {
    topic: useId(),
    make: useId(),
    length: useId(),
    audience: useId(),
    notes: useId(),
    error: useId(),
  };
  const [topic, setTopic] = useState("");
  const [make, setMake] = useState<Make>("videos");
  const [notes, setNotes] = useState("");
  const [targetLength, setTargetLength] = useState(TARGET_LENGTHS[1]);
  const [audience, setAudience] = useState("Intermediate devs");
  const [showError, setShowError] = useState(false);
  const [showNotes, setShowNotes] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  async function analyze(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!topic.trim()) {
      setShowError(true);
      return;
    }
    setIsSaving(true);
    setSaveError(null);
    try {
      const { data } = await api.POST("/topics", {
        body: {
          title: topic,
          brief: notes,
          audience,
          target_minutes: targetLength.minutes,
          shorts_only: make === "shorts",
        },
      });
      if (data) {
        router.push(`/topics/${data.id}/analyzing`);
        return;
      }
      setSaveError("Couldn't save the topic. Try again.");
    } catch {
      setSaveError("Couldn't reach the API. Check it is running, then try again.");
    }
    setIsSaving(false);
  }

  const isInvalid = showError && !topic.trim();
  const shortsOnly = make === "shorts";
  return (
    <Card id="new" className="scroll-mt-6">
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle className="text-lg font-semibold">New topic</CardTitle>
        <CardDescription>
          {shortsOnly
            ? "Zais researches it, then plans up to 3 stand-alone shorts from the checked facts"
            : "Zais decides single video or series, then researches it once for every video"}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={analyze} noValidate className="flex flex-col gap-4">
          <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <div className="flex flex-col gap-1.5 sm:col-span-2">
              <Label htmlFor={ids.topic}>Topic</Label>
              <Input
                id={ids.topic}
                value={topic}
                onChange={(event) => setTopic(event.target.value)}
                placeholder={shortsOnly ? "What should the shorts teach?" : "What should the video teach?"}
                aria-invalid={isInvalid || undefined}
                aria-describedby={isInvalid ? ids.error : undefined}
              />
              {isInvalid && (
                <p id={ids.error} className="text-sm text-destructive">
                  Enter a topic to analyze.
                </p>
              )}
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor={ids.make}>Make</Label>
              <Select
                value={make}
                onValueChange={(value) => setMake(MAKES.find((option) => option.value === value)?.value ?? make)}
              >
                <SelectTrigger id={ids.make} className="w-full">
                  <SelectValue>{MAKES.find((option) => option.value === make)?.label}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {MAKES.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {shortsOnly ? (
              <div className="flex flex-col gap-1.5">
                <p className="text-sm leading-none font-medium">Length</p>
                <p className="flex min-h-9 items-center text-sm text-muted-foreground">
                  Up to 3, under 1 min
                </p>
              </div>
            ) : (
              <div className="flex flex-col gap-1.5">
                <Label htmlFor={ids.length}>Target length</Label>
                <Select
                  value={targetLength.label}
                  onValueChange={(label) =>
                    setTargetLength(TARGET_LENGTHS.find((length) => length.label === label) ?? targetLength)
                  }
                >
                  <SelectTrigger id={ids.length} className="w-full">
                    {/* Children so the value shows before hydration too. */}
                    <SelectValue>{targetLength.label}</SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {TARGET_LENGTHS.map((length) => (
                      <SelectItem key={length.label} value={length.label}>
                        {length.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
            <div className="flex flex-col gap-1.5">
              <Label htmlFor={ids.audience}>Audience</Label>
              <Select value={audience} onValueChange={setAudience}>
                <SelectTrigger id={ids.audience} className="w-full">
                  <SelectValue>{audience}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {AUDIENCES.map((option) => (
                    <SelectItem key={option} value={option}>
                      {option}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          {showNotes && (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor={ids.notes}>Notes and links</Label>
              <Textarea
                id={ids.notes}
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                placeholder="Anything the research should read first: links, repos, papers, your angle."
              />
            </div>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={isSaving}>
              {isSaving ? "Starting…" : "Analyze topic"}
            </Button>
            <Button
              type="button"
              variant="outline"
              aria-expanded={showNotes}
              onClick={() => setShowNotes((shown) => !shown)}
            >
              {showNotes ? "Hide notes and links" : "Add notes and links"}
            </Button>
            {saveError && (
              <p role="alert" className="text-sm text-destructive">
                {saveError}
              </p>
            )}
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
