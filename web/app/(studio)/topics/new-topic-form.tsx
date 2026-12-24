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

const TARGET_LENGTHS = ["10–15 min", "20–30 min", "45+ min"];
const AUDIENCES = ["Beginners", "Intermediate devs", "Advanced"];

/**
 * New topic. Mock for M2: "Analyze topic" opens the Analyzing screen of a sample topic.
 * M4 posts to the API and opens the new topic's analysis instead.
 */
export function NewTopicForm({ analyzingHref }: { analyzingHref: string }) {
  const router = useRouter();
  const ids = { topic: useId(), length: useId(), audience: useId(), notes: useId(), error: useId() };
  const [topic, setTopic] = useState("");
  const [targetLength, setTargetLength] = useState("20–30 min");
  const [audience, setAudience] = useState("Intermediate devs");
  const [showError, setShowError] = useState(false);
  const [showNotes, setShowNotes] = useState(false);

  function analyze(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!topic.trim()) {
      setShowError(true);
      return;
    }
    router.push(analyzingHref);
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
                placeholder="Anything the research should read first: links, repos, papers, your angle."
              />
            </div>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit">Analyze topic</Button>
            <Button
              type="button"
              variant="outline"
              aria-expanded={showNotes}
              onClick={() => setShowNotes((shown) => !shown)}
            >
              {showNotes ? "Hide notes and links" : "Add notes and links"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
