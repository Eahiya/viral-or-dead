"use client";

import { useRouter } from "next/navigation";
import { type DragEvent, useState } from "react";

import { precheck, uploadVideo } from "@/lib/api";
import { formatShare } from "@/lib/chart";

export function UploadZone() {
  const router = useRouter();
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const busy = progress !== null;

  async function send(file: File | undefined) {
    if (!file || busy) return;
    const problem = precheck(file);
    setError(problem);
    if (problem) return;
    setProgress(0);
    try {
      const analysis = await uploadVideo(file, setProgress);
      router.push(`/a/${analysis.id}`);
    } catch (failure) {
      setError((failure as Error).message);
      setProgress(null);
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void send(event.dataTransfer.files[0]);
  }

  return (
    <div className="flex grow flex-col gap-4">
      <label
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={`relative flex min-h-64 grow flex-col items-center justify-center gap-2 overflow-hidden border-2 border-dashed bg-panel p-6 text-center text-balance transition-colors duration-(--duration-micro) has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-ink ${
          dragging ? "border-ink" : "border-rule"
        } ${busy ? "" : "cursor-pointer hover:border-muted"}`}
      >
        <input
          type="file"
          accept="video/mp4,video/quicktime,.mp4,.mov"
          disabled={busy}
          className="sr-only"
          onChange={(event) => {
            void send(event.target.files?.[0]);
            event.target.value = ""; // Choosing the same file again must still work.
          }}
        />
        <span className="text-xl font-semibold">
          {!busy && (dragging ? "Let go to upload" : "Drop a reel here, or choose a file")}
          {busy && (progress < 1 ? "Uploading" : "Checking the video")}
        </span>
        <span className="text-muted">
          {busy && progress < 1 ? (
            <span className="font-mono">{formatShare(progress)}</span>
          ) : (
            "MP4 or MOV, 3 to 90 seconds, up to 200 MB"
          )}
        </span>
        {busy && (
          <span
            aria-hidden
            className="absolute inset-x-0 bottom-0 h-1 origin-left bg-ink transition-transform duration-(--duration-micro)"
            style={{ transform: `scaleX(${progress})` }}
          />
        )}
      </label>
      <p role="alert" className="min-h-7 text-lg">
        {error}
      </p>
    </div>
  );
}
