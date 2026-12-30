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
  return (
    <Confirm
      action="Delete video and report"
      busy="Deleting"
      title="Delete this video and its report?"
      text="The video and everything measured from it are removed. This cannot be undone. If you locked the prediction, it stays on the scoreboard with its results."
      cancel="Keep it"
      run={async () => {
        if (!(await deleteAnalysis(id))) {
          return "Nothing was deleted, because the API did not answer. Try again.";
        }
        router.push("/");
        return null;
      }}
    />
  );
}

/** A button for something that cannot be undone. It asks first. */
export function Confirm({
  action,
  busy,
  title,
  text,
  cancel,
  run,
}: {
  action: string;
  busy: string;
  title: string;
  text: string;
  cancel: string;
  /** Returns what went wrong, or null. */
  run: () => Promise<string | null>;
}) {
  const [open, setOpen] = useState(false);
  const [running, setRunning] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function confirm() {
    setRunning(true);
    const found = await run();
    setRunning(false);
    setProblem(found);
    if (!found) setOpen(false);
  }

  return (
    <AlertDialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setProblem(null);
      }}
    >
      <AlertDialog.Trigger className="cursor-pointer border border-rule px-5 py-3 hover:border-ink">
        {action}
      </AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-10 bg-ground/80" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-10 w-[min(28rem,calc(100vw-2.5rem))] -translate-1/2 border border-muted bg-panel p-6">
          <AlertDialog.Title className="text-xl font-semibold">{title}</AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-muted">{text}</AlertDialog.Description>
          <div className="mt-6 flex flex-wrap gap-4">
            <AlertDialog.Cancel className="cursor-pointer border border-rule px-4 py-2 hover:border-ink">
              {cancel}
            </AlertDialog.Cancel>
            <button
              type="button"
              onClick={confirm}
              disabled={running}
              className="cursor-pointer bg-ink px-4 py-2 font-semibold text-ground"
            >
              {running ? busy : action}
            </button>
          </div>
          <p role="alert" className="mt-2">
            {problem}
          </p>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
