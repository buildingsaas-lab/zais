"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { useScriptCommands } from "@/lib/script-commands";

/** The script waits for review: approve it (then on to the voiceover), or ask for changes. */
export function ReviewActions({
  videoId,
  voiceHref,
  revisionsLeft,
}: {
  videoId: string;
  voiceHref: string;
  revisionsLeft: number;
}) {
  const router = useRouter();
  const commands = useScriptCommands(videoId);
  const [error, setError] = useState<string | null>(null);

  async function approve() {
    const failure = await commands.approve();
    setError(failure);
    if (!failure) router.push(voiceHref);
  }

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex flex-wrap gap-2">
        {revisionsLeft > 0 && (
          <RequestChanges videoId={videoId} revisionsLeft={revisionsLeft} />
        )}
        <Button disabled={commands.isPending} onClick={approve}>
          Approve + make voiceover
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

function RequestChanges({ videoId, revisionsLeft }: { videoId: string; revisionsLeft: number }) {
  const router = useRouter();
  const commands = useScriptCommands(videoId);
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const ids = { note: useId(), hint: useId() };

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const failure = await commands.requestChanges(note.trim());
    setError(failure);
    if (failure) return;
    setOpen(false);
    router.refresh();
  }

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="outline">Request changes</Button>
      </SheetTrigger>
      <SheetContent>
        <form onSubmit={send} className="flex h-full flex-col">
          <SheetHeader>
            <SheetTitle>Request changes</SheetTitle>
            <SheetDescription>
              The writer revises every section from your current draft, keeping your edits, then
              it comes back for review. {revisionsLeft === 1 ? "This is the last round." : `${revisionsLeft} rounds left.`}
            </SheetDescription>
          </SheetHeader>
          <div className="flex flex-col gap-1.5 px-4">
            <Label htmlFor={ids.note}>What should change?</Label>
            <Textarea
              id={ids.note}
              rows={6}
              required
              value={note}
              onChange={(event) => setNote(event.target.value)}
              aria-describedby={ids.hint}
              placeholder="Less jargon in the intro, and a concrete example in scene 4."
            />
            <p id={ids.hint} className="text-xs text-muted-foreground">
              Say which scenes, and what you want instead.
            </p>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
          </div>
          <SheetFooter>
            <Button type="submit" disabled={commands.isPending || !note.trim()}>
              Send to the writer
            </Button>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  );
}
