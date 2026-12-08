# Studio — design handoff for Claude Code

Source canvas: https://claude.ai/artifact/Urmht8ZyAEjwuJGynY3vg8
The `screens/*.dc.html` files are the design source. Each is a self-contained HTML mockup
(template markup + a small `renderVals()` with sample data). Treat them as the visual spec:
rebuild them as Next.js + Tailwind + shadcn/ui, do not ship them as-is.

## Stack
- Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui (style: default, base color: zinc, radius 0.5rem)
- Fonts: Inter (UI), JetBrains Mono (timestamps, code, scene numbers) via `next/font/google`
- Icons: lucide-react

## Information architecture
Topic is the root. Videos live under a topic. Each video has four stages.

| Route | Screen file | Notes |
|---|---|---|
| `/topics` | Main.dc.html | All topics grid + "New topic" form (`#new`) |
| `/topics/[topicId]/analyzing` | Analyze.dc.html | Live progress while topic_analyzer + research run (SSE) |
| `/topics/[topicId]` | Topic.dc.html | Videos list with 4-stage progress, shared research pack, "why a series" signals |
| `/topics/[topicId]/videos/[videoId]/script` | Script.dc.html | Scene list, narration editor, sources panel; Approve resumes the LangGraph interrupt |
| `/topics/[topicId]/videos/[videoId]/voice` | Voice.dc.html | Per-scene voiceover clips, "Script changed" = stale clip, Kokoro / Qwen clone switch |
| `/topics/[topicId]/videos/[videoId]/render` | Render.dc.html | Preview, scene timeline (widths = narration length), word timings, render critic log, render settings |
| `/topics/[topicId]/videos/[videoId]/repurpose` | Repurpose.dc.html | 9:16 shorts + platform cards with limit checks |

Layouts:
- `app/(studio)/layout.tsx`: sidebar (logo, "+ New topic", "All topics", topic tree with nested episodes and status dots, Voice + style, Settings) + main.
- `videos/[videoId]/layout.tsx`: breadcrumb (Topics / topic / Ep n), title row with page-specific actions, and the 4 stage tabs (Script · Voiceover · Render · Repurpose), each with a status dot.

## Tokens (map to shadcn CSS variables)
| Use | Hex | shadcn / Tailwind |
|---|---|---|
| Page background | #fafafa | `bg-zinc-50` |
| Card | #ffffff | `--card` / `bg-card` |
| Text | #09090b | `--foreground` |
| Muted text | #52525b | `text-zinc-600` (keep this, not zinc-500, for contrast) |
| Border | #e4e4e7 | `--border` |
| Subtle fill / active nav | #f4f4f5 | `--muted`, `--accent` |
| Primary button | #18181b on #fafafa | `--primary` |
| Radius | 8px cards, 6px controls, full pills | `--radius: 0.5rem` |

Status colors (dots, badges, progress):
| Status | Dot | Badge bg / border / text |
|---|---|---|
| Done | #16a34a | #f0fdf4 / #86efac / #166534 |
| Needs you | #d97706 | #fffbeb / #fcd34d / #92400e |
| Running | #2563eb (pulsing) | #eff6ff / #93c5fd / #1e40af |
| Not started | #d4d4d8 | default outline badge |

Put these in a `StatusDot` and `StatusBadge` component driven by one `Status` enum shared with the API.

## shadcn components to use
Button (default + outline + sm), Card, Badge, Input, Textarea, Select, Label, Table, Tabs (or a link-tab nav for routed tabs),
Breadcrumb, Progress, Separator, Sidebar (collapsible tree), ScrollArea, Tooltip, Skeleton (streaming states), Sonner (toasts).

## Behaviour notes from the design
- Analyzing screen and render critic log are live: subscribe to the job's SSE stream; pulse = running.
- Script "Approve" = POST resume for the paused LangGraph thread; button then routes to Voiceover.
- Voiceover rows go stale when that scene's narration changes; "Regenerate changed" only redoes stale clips.
- Timeline scene widths are proportional to narration duration, min 40px.
- Repurpose cards show `current / limit` and a Fits / Too long badge.
- Every page must work at phone width: sidebar stacks above content, toolbars wrap, tables scroll horizontally.
- Accessibility: real buttons/links, aria-current on active nav and tab, aria-label on icon-only buttons, text contrast ≥ 4.5:1.

## Suggested first prompt for Claude Code
"Read design/DESIGN_HANDOFF.md and the screens in design/screens. Set up Next.js + Tailwind + shadcn (zinc, radius 0.5rem),
build the studio layout and the video layout with routed tabs, then build each screen with typed mock data in lib/mock.ts.
Match the screens closely. Start with /topics and /topics/[topicId], then stop so I can review."
