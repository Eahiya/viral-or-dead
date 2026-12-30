"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type DragEvent, useEffect, useRef, useState, ViewTransition } from "react";

import { precheck, uploadVideo } from "@/lib/api";
import { formatShare } from "@/lib/chart";
import { capture, handOver } from "@/lib/handoff";
import { useSession } from "@/lib/session";

export function UploadZone() {
  const { who } = useSession();
  if (who === "visitor") {
    return (
      <Link
        href="/login"
        className="flex min-h-64 flex-col items-center justify-center gap-2 border-2 border-dashed border-rule bg-panel p-6 text-center text-balance hover:border-muted"
      >
        <span className="text-xl font-semibold">Log in to analyse a reel</span>
        <span className="text-muted">Uploads are for the owner. The demo below is open to everyone.</span>
      </Link>
    );
  }
  return <DropZone />;
}

function DropZone() {
  const router = useRouter();
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [preview, setPreview] = useState<string | null>(null);
  const thumbnail = useRef<HTMLVideoElement>(null);
  const busy = progress !== null;

  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  async function send(file: File | undefined) {
    if (!file || busy) return;
    const problem = precheck(file);
    setError(problem);
    if (problem) return;
    setProgress(0);
    setPreview(URL.createObjectURL(file));
    try {
      const analysis = await uploadVideo(file, setProgress);
      handOver({ analysis, poster: capture(thumbnail.current) });
      router.push(`/a/${analysis.id}`);
    } catch (failure) {
      setError((failure as Error).message);
      setProgress(null);
      setPreview(null);
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void send(event.dataTransfer.files[0]);
  }

  return (
    <div className="flex flex-col gap-4">
      <label
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={`relative flex min-h-64 flex-col items-center justify-center gap-2 overflow-hidden border-2 border-dashed bg-panel p-6 text-center text-balance transition-colors duration-(--duration-micro) has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-ink ${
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
        {preview && (
          <ViewTransition name="reel" share="reel" default="none">
            <video
              ref={thumbnail}
              src={preview}
              muted
              playsInline
              preload="auto"
              aria-hidden
              className="mb-4 aspect-9/16 h-44 bg-ground object-contain"
            />
          </ViewTransition>
        )}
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
