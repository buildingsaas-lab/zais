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

const TARGET_LENGTHS = ["10–15 min", "20–30 min", "45+ min"];
const AUDIENCES = ["Beginners", "Intermediate devs", "Advanced"];

/**
 * New topic: saves it and starts its analysis, then opens the Analyzing screen.
 * Target length and audience aren't sent yet; the analysis graph (M4) adds them to the topic.
 */
export function NewTopicForm() {
  const router = useRouter();
  const ids = { topic: useId(), length: useId(), audience: useId(), notes: useId(), error: useId() };
  const [topic, setTopic] = useState("");
  const [notes, setNotes] = useState("");
  const [targetLength, setTargetLength] = useState("20–30 min");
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
      const { data } = await api.POST("/topics", { body: { title: topic, brief: notes } });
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
  return (
    <Card id="new" className="scroll-mt-6">
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle className="text-lg font-semibold">New topic</CardTitle>
        <CardDescription>
          Zais decides single video or series, then researches it once for every video
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={analyze} noValidate className="flex flex-col gap-4">
          <div className="grid items-start gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="flex flex-col gap-1.5 sm:col-span-2">
              <Label htmlFor={ids.topic}>Topic</Label>
              <Input
                id={ids.topic}
                value={topic}
                onChange={(event) => setTopic(event.target.value)}
                placeholder="What should the video teach?"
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
              <Label htmlFor={ids.length}>Target length</Label>
              <Select value={targetLength} onValueChange={setTargetLength}>
                <SelectTrigger id={ids.length} className="w-full">
                  {/* Children so the value shows before hydration too. */}
                  <SelectValue>{targetLength}</SelectValue>
                </SelectTrigger>
                <SelectContent>
                  {TARGET_LENGTHS.map((length) => (
                    <SelectItem key={length} value={length}>
                      {length}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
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
