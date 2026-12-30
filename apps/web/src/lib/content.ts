import type { TextSample, Word } from "./api";

export type Span = { start: number; end: number; text: string };

// Shorter pauses than this are part of the same phrase.
const PAUSE_SECONDS = 0.35;

/** Words joined into phrases, split where the speaker pauses. */
export function phrases(words: Word[]): Span[] {
  const spans: Span[] = [];
  for (const word of words) {
    const last = spans.at(-1);
    if (last && word.start - last.end < PAUSE_SECONDS) {
      last.end = word.end;
      last.text += ` ${word.text}`;
    } else {
      spans.push({ ...word });
    }
  }
  return spans;
}

/** Each on-screen text, from the first sample that shows it to the first that does not. */
export function textSpans(samples: TextSample[], duration: number): Span[] {
  const spans: Span[] = [];
  let showing: Span | undefined;
  for (const { time, lines } of samples) {
    const text = lines.map((line) => line.text).join(" ");
    if (showing?.text === text) continue;
    if (showing) showing.end = time;
    showing = text ? { start: time, end: duration, text } : undefined;
    if (showing) spans.push(showing);
  }
  return spans;
}
