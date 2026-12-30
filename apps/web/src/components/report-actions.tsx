"use client";

import { useRouter } from "next/navigation";
import { AlertDialog } from "radix-ui";
import { useState } from "react";

import { deleteAnalysis, makeCut, retryAnalysis } from "@/lib/api";

export function RetryButton({ id, onRestart }: { id: string; onRestart: () => void }) {
  const [state, setState] = useState<"idle" | "starting" | "failed">("idle");

  async function retry() {
    setState("starting");
    if (await retryAnalysis(id)) onRestart();
    else setState("failed");
  }

  return (
    <div>
      <button
        type="button"
        onClick={retry}
        disabled={state === "starting"}
        className="cursor-pointer border border-ink bg-ink px-5 py-3 font-semibold text-ground"
      >
        {state === "starting" ? "Starting" : "Run the analysis again"}
      </button>
      <p role="alert">
        {state === "failed" && "It could not be started. Check System status, then try again."}
      </p>
    </div>
  );
}

/** Starts the new cut and opens the page that shows it, or calls `onStart` when already there. */
export function MakeCutButton({ id, onStart }: { id: string; onStart?: () => void }) {
  const router = useRouter();
  const [state, setState] = useState<"idle" | "starting" | "failed">("idle");

  async function start() {
    setState("starting");
    if (!(await makeCut(id))) return setState("failed");
    if (onStart) onStart();
    else router.push(`/a/${id}/fix`);
  }

  return (
    <div className="mt-8">
      <button
        type="button"
        onClick={start}
        disabled={state === "starting"}
        className="cursor-pointer border border-ink bg-ink px-5 py-3 font-semibold text-ground"
      >
        {state === "starting" ? "Starting" : "Fix it"}
      </button>
      <p className="mt-3 text-sm text-muted">
        Makes a new cut with the tested edits. Your video is not changed.
      </p>
      <p role="alert">
        {state === "failed" && "It could not be started. Check System status, then try again."}
      </p>
    </div>
  );
}

export function DeleteButton({ id }: { id: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<"idle" | "deleting" | "failed">("idle");

  async function remove() {
    setState("deleting");
    if (await deleteAnalysis(id)) router.push("/");
    else setState("failed");
  }

  return (
    <AlertDialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setState("idle");
      }}
    >
      <AlertDialog.Trigger className="cursor-pointer border border-rule px-5 py-3 hover:border-ink">
        Delete video and report
      </AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 bg-ground/80" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 w-[min(28rem,calc(100vw-2.5rem))] -translate-1/2 border border-muted bg-panel p-6">
          <AlertDialog.Title className="text-xl font-semibold">
            Delete this video and its report?
          </AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-muted">
            The video and everything measured from it are removed. This cannot be undone.
          </AlertDialog.Description>
          <div className="mt-6 flex flex-wrap gap-4">
            <AlertDialog.Cancel className="cursor-pointer border border-rule px-4 py-2 hover:border-ink">
              Keep it
            </AlertDialog.Cancel>
            <button
              type="button"
              onClick={remove}
              disabled={state === "deleting"}
              className="cursor-pointer bg-ink px-4 py-2 font-semibold text-ground"
            >
              {state === "deleting" ? "Deleting" : "Delete video and report"}
            </button>
          </div>
          <p role="alert" className="mt-2">
            {state === "failed" &&
              "Nothing was deleted, because the API did not answer. Try again."}
          </p>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
