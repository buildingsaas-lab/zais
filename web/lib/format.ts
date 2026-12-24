/** 130 → "2:10". */
export function formatClock(seconds: number): string {
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

/** 1440 → "~24 min"; under a minute → "<1 min". */
export function formatMinutes(seconds: number): string {
  return seconds < 60 ? "<1 min" : `~${Math.round(seconds / 60)} min`;
}

export function countWords(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

/** Kokoro af_heart at 1.0× read 144 words in 57 s in the media spike: about 2.5 words a second. */
export const WORDS_PER_SECOND = 2.5;

export function readingSeconds(words: number): number {
  return Math.max(1, Math.round(words / WORDS_PER_SECOND));
}

/** 164.1 → "2:44.1", for word timings. */
export function formatTimestamp(seconds: number): string {
  const tenths = Math.round(seconds * 10);
  const minutes = Math.floor(tenths / 600);
  const rest = (tenths % 600) / 10;
  return `${minutes}:${rest.toFixed(1).padStart(4, "0")}`;
}

/** 2 → "02", as scene numbers are shown. */
export function sceneNumber(position: number): string {
  return String(position).padStart(2, "0");
}
