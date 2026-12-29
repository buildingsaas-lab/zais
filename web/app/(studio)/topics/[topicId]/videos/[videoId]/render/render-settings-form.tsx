"use client";

import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { RenderSettings } from "@/lib/api";
import { useRenderCommands } from "@/lib/render-commands";

type Option<T> = { value: T; label: string; disabled?: boolean };

const ENGINES: Option<RenderSettings["backend"]>[] = [
  { value: "hyperframes", label: "HyperFrames" },
  { value: "remotion", label: "Remotion (not set up yet)", disabled: true },
];
const QUALITIES: Option<RenderSettings["quality"]>[] = [
  { value: "draft", label: "Draft (fastest)" },
  { value: "standard", label: "Standard" },
  { value: "high", label: "High (slowest)" },
];
const RESOLUTIONS: Option<RenderSettings["resolution"]>[] = [
  { value: "1080p", label: "1920 × 1080" },
  { value: "4k", label: "3840 × 2160" },
];
/** A short renders upright: the same sizes, width and height swapped. */
const VERTICAL_RESOLUTIONS: Option<RenderSettings["resolution"]>[] = [
  { value: "1080p", label: "1080 × 1920" },
  { value: "4k", label: "2160 × 3840" },
];
const FRAME_RATES: Option<RenderSettings["fps"]>[] = [
  { value: 30, label: "30 fps" },
  { value: 60, label: "60 fps" },
];

/** How the video renders, saved as soon as it changes. A change makes the last render stale. */
export function RenderSettingsForm({
  videoId,
  settings,
  isBusy,
  isVertical = false,
}: {
  videoId: string;
  settings: RenderSettings;
  isBusy: boolean;
  isVertical?: boolean;
}) {
  const router = useRouter();
  const commands = useRenderCommands(videoId);
  const [error, setError] = useState<string | null>(null);

  async function save(change: Partial<RenderSettings>) {
    const failure = await commands.saveSettings({ ...settings, ...change });
    setError(failure);
    if (!failure) router.refresh();
  }

  const disabled = commands.isPending || isBusy;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Render settings</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="gap-3">
        <SettingSelect
          label="Engine"
          options={ENGINES}
          value={settings.backend}
          disabled={disabled}
          onChange={(backend) => save({ backend })}
        />
        <SettingSelect
          label="Quality"
          options={QUALITIES}
          value={settings.quality}
          disabled={disabled}
          onChange={(quality) => save({ quality })}
        />
        <div className="grid grid-cols-2 gap-3">
          <SettingSelect
            label="Resolution"
            options={isVertical ? VERTICAL_RESOLUTIONS : RESOLUTIONS}
            value={settings.resolution}
            disabled={disabled}
            onChange={(resolution) => save({ resolution })}
          />
          <SettingSelect
            label="Frame rate"
            options={FRAME_RATES}
            value={settings.fps}
            disabled={disabled}
            onChange={(fps) => save({ fps })}
          />
        </div>
        <CardDescription className="text-xs">
          Theme: Building SaaS. The voice is set on the Voiceover tab.
        </CardDescription>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

/** A labelled select of fixed options; it reports only a change of value. */
export function SettingSelect<T extends string | number>({
  label,
  options,
  value,
  disabled,
  onChange,
}: {
  label: string;
  options: Option<T>[];
  value: T;
  disabled: boolean;
  onChange: (value: T) => void;
}) {
  const id = useId();
  const current = options.find((option) => option.value === value);
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Select
        value={String(value)}
        disabled={disabled}
        onValueChange={(picked) => {
          const option = options.find((candidate) => String(candidate.value) === picked);
          if (option && option.value !== value) onChange(option.value);
        }}
      >
        <SelectTrigger id={id} className="w-full min-w-0">
          <SelectValue>{current?.label}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {options.map((option) => (
            <SelectItem key={option.value} value={String(option.value)} disabled={option.disabled}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
