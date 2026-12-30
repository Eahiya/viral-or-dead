"use client";

import { type FormEvent, useState } from "react";

import { HomeLink, Message } from "@/components/message";
import { logIn } from "@/lib/api";
import { safeNext, useSession } from "@/lib/session";

export function LoginForm() {
  const { who } = useSession();
  const [password, setPassword] = useState("");
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  if (who === "owner") {
    return (
      <Message title="You’re in" text="There is nothing to log in to right now.">
        <HomeLink>Analyse a video</HomeLink>
      </Message>
    );
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    setSending(true);
    const [refused] = await logIn(password);
    if (refused) {
      setProblem(refused);
      setSending(false);
      return;
    }
    const { search, origin } = window.location;
    // A full page load, so that every part of the page asks again who is there.
    window.location.assign(safeNext(new URLSearchParams(search).get("next"), origin));
  }

  return (
    <div className="px-5 pt-6 pb-16 sm:px-10 sm:pt-12">
      <h1 className="font-display text-title font-extrabold text-balance">Log in</h1>
      <p className="mt-6 max-w-[60ch] text-lg text-muted">
        Uploads and reports on this site belong to its owner. The demo and the scoreboard are open to
        everyone.
      </p>
      <form onSubmit={send} className="mt-8 max-w-sm">
        <label>
          Password
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => {
              setProblem(null);
              setPassword(event.target.value);
            }}
            className="mt-2 w-full border border-muted bg-panel px-3 py-2"
          />
        </label>
        <button
          type="submit"
          disabled={sending}
          className="mt-5 cursor-pointer border border-ink bg-ink px-5 py-3 font-semibold text-ground"
        >
          {sending ? "Logging in" : "Log in"}
        </button>
        <p role="alert" className="mt-4 min-h-6">
          {problem}
        </p>
      </form>
    </div>
  );
}
