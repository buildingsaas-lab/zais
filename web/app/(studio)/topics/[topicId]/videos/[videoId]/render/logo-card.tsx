"use client";

import { cn } from "cn";
import { useRouter } from "next/navigation";
import { useId, useRef, useState } from "react";

import { SettingSelect } from "@/app/(studio)/topics/[topicId]/videos/[videoId]/render/render-settings-form";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  BRAND_MARK_URL,
  type LogoBox,
  type LogoOut,
  type RenderSettings,
  type ShownLogo,
} from "@/lib/api";
import { MAX_LOGO_BYTES, useLogoCommands } from "@/lib/logo-commands";
import { useRenderCommands } from "@/lib/render-commands";

const MARK_NAME = "Building SaaS mark";
const SIZES: { value: RenderSettings["logo_size"]; label: string }[] = [
  { value: "small", label: "Small" },
  { value: "medium", label: "Medium" },
  { value: "large", label: "Large" },
];

/**
 * The logo top right of the video: which one this video shows and how big, and the studio's
 * logos, shared by every video (upload one, make one the default, remove one). A change makes
 * the last render stale; scenes aren't written again.
 */
export function LogoCard({
  videoId,
  settings,
  shown,
  box,
  logos,
  isBusy,
  isVertical,
}: {
  videoId: string;
  settings: RenderSettings;
  shown: ShownLogo;
  box: LogoBox;
  logos: LogoOut[];
  isBusy: boolean;
  isVertical: boolean;
}) {
  const router = useRouter();
  const renderCommands = useRenderCommands(videoId);
  const logoCommands = useLogoCommands();
  const [error, setError] = useState<string | null>(null);
  const disabled = renderCommands.isPending || logoCommands.isPending || isBusy;
  const defaultName = logos.find((logo) => logo.is_default)?.name ?? MARK_NAME;
  const choices = [
    { value: "default", label: `Default (${defaultName})` },
    { value: "mark", label: MARK_NAME },
    ...logos.map((logo) => ({ value: logo.id, label: logo.name })),
    { value: "none", label: "No logo" },
  ];

  async function done(failure: string | null) {
    setError(failure);
    if (!failure) router.refresh();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base font-semibold">
          <h2>Logo</h2>
        </CardTitle>
        <CardDescription>Top right of every scene, scaled to fit its box.</CardDescription>
      </CardHeader>
      <CardContent className="gap-4">
        <LogoPreview src={shownUrl(shown, logos)} name={shown.name} box={box} isVertical={isVertical} />
        <div className="grid grid-cols-[minmax(0,1fr)_7.5rem] gap-3">
          <SettingSelect
            label="This video shows"
            options={choices}
            value={settings.logo}
            disabled={disabled}
            onChange={async (logo) => done(await renderCommands.saveSettings({ ...settings, logo }))}
          />
          <SettingSelect
            label="Size"
            options={SIZES}
            value={settings.logo_size}
            disabled={disabled || shown.kind === "none"}
            onChange={async (logo_size) =>
              done(await renderCommands.saveSettings({ ...settings, logo_size }))
            }
          />
        </div>
        <YourLogos
          logos={logos}
          disabled={disabled}
          onDefault={async (logoId) => done(await logoCommands.makeDefault(logoId))}
          onRemove={async (logoId) => done(await logoCommands.remove(logoId))}
          onUpload={async (file) => done(await logoCommands.upload(file))}
          onTooBig={() => setError("That file is over 5 MB. Try a smaller PNG, JPEG or WebP.")}
        />
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function shownUrl(shown: ShownLogo, logos: LogoOut[]): string | null {
  if (shown.kind === "mark") return BRAND_MARK_URL;
  if (shown.kind === "uploaded") return logos.find((logo) => logo.id === shown.logo_id)?.url ?? null;
  return null;
}

/** The frame with the logo where the video draws it, at its size; the dashed line is its box. */
function LogoPreview({
  src,
  name,
  box,
  isVertical,
}: {
  src: string | null;
  name: string;
  box: LogoBox;
  isVertical: boolean;
}) {
  const place = {
    top: `${(box.top / box.frame_height) * 100}%`,
    right: `${(box.right / box.frame_width) * 100}%`,
    width: `${(box.width / box.frame_width) * 100}%`,
    height: `${(box.height / box.frame_height) * 100}%`,
  };
  return (
    <div
      role="img"
      aria-label={src ? `Where the logo goes: ${name}, top right` : "This video shows no logo"}
      className={cn(
        "relative overflow-hidden rounded-md bg-zinc-800",
        isVertical ? "mx-auto aspect-[9/16] w-full max-w-40" : "aspect-video w-full"
      )}
    >
      {src ? (
        <>
          <div className="absolute border border-dashed border-zinc-500" style={place} />
          {/* A logo straight from the media store or the API: nothing for next/image to do. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt="" className="absolute object-contain object-right-top" style={place} />
        </>
      ) : (
        <span className="absolute inset-0 flex items-center justify-center text-xs text-zinc-300">
          No logo
        </span>
      )}
    </div>
  );
}

function YourLogos({
  logos,
  disabled,
  onDefault,
  onRemove,
  onUpload,
  onTooBig,
}: {
  logos: LogoOut[];
  disabled: boolean;
  onDefault: (logoId: string | null) => void;
  onRemove: (logoId: string) => void;
  onUpload: (file: File) => void;
  onTooBig: () => void;
}) {
  const headingId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const markIsDefault = !logos.some((logo) => logo.is_default);

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <h3 id={headingId} className="text-sm font-medium">
        Logos for every video
      </h3>
      <ul className="flex flex-col divide-y rounded-md border">
        <LogoRow src={BRAND_MARK_URL} name={MARK_NAME} note="Built in">
          {markIsDefault ? (
            <Badge variant="secondary">Default</Badge>
          ) : (
            <Button variant="ghost" size="xs" disabled={disabled} onClick={() => onDefault(null)}>
              Make default
            </Button>
          )}
        </LogoRow>
        {logos.map((logo) =>
          removing === logo.id ? (
            <li key={logo.id} className="flex flex-col gap-2 p-2 text-[13px]">
              <p>
                Remove {logo.name}? Videos that show it go back to the default logo.
              </p>
              <div className="flex gap-2">
                <Button
                  variant="destructive"
                  size="xs"
                  disabled={disabled}
                  onClick={() => {
                    setRemoving(null);
                    onRemove(logo.id);
                  }}
                >
                  Remove
                </Button>
                <Button variant="ghost" size="xs" onClick={() => setRemoving(null)}>
                  Keep it
                </Button>
              </div>
            </li>
          ) : (
            <LogoRow key={logo.id} src={logo.url} name={logo.name}>
              {logo.is_default ? (
                <Badge variant="secondary">Default</Badge>
              ) : (
                <Button
                  variant="ghost"
                  size="xs"
                  disabled={disabled}
                  onClick={() => onDefault(logo.id)}
                >
                  Make default
                </Button>
              )}
              <Button
                variant="ghost"
                size="xs"
                disabled={disabled}
                aria-label={`Remove ${logo.name}`}
                onClick={() => setRemoving(logo.id)}
              >
                Remove
              </Button>
            </LogoRow>
          )
        )}
      </ul>
      <input
        ref={input}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (!file) return;
          if (file.size > MAX_LOGO_BYTES) onTooBig();
          else onUpload(file);
        }}
      />
      <Button
        variant="outline"
        className="self-start"
        disabled={disabled}
        onClick={() => input.current?.click()}
      >
        Upload a logo
      </Button>
      <p className="text-xs text-muted-foreground">
        PNG, JPEG or WebP, up to 5 MB. A transparent background looks best.
      </p>
    </section>
  );
}

function LogoRow({
  src,
  name,
  note,
  children,
}: {
  src: string;
  name: string;
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <li className="flex items-center gap-3 p-2">
      <span className="flex h-8 w-16 shrink-0 items-center justify-center rounded bg-zinc-800 p-1">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt="" className="max-h-full max-w-full object-contain" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col text-[13px]">
        <span className="truncate" title={name}>
          {name}
        </span>
        {note && <span className="text-xs text-muted-foreground">{note}</span>}
      </span>
      <span className="flex shrink-0 items-center gap-1">{children}</span>
    </li>
  );
}
