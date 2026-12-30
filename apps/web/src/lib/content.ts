type Sample = { time: number; lines: { text: string }[] };

/** Every time the on-screen text changes to something new. */
export function textMoments(samples: Sample[]): { time: number; text: string }[] {
  const moments: { time: number; text: string }[] = [];
  let previous = "";
  for (const sample of samples) {
    const text = sample.lines.map((line) => line.text).join(" ");
    if (text && text !== previous) moments.push({ time: sample.time, text });
    previous = text;
  }
  return moments;
}
