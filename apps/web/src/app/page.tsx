import Link from "next/link";

import { Demo } from "@/components/demo";
import { UploadZone } from "@/components/upload-zone";
import { DEMO_ONLY, REPOSITORY } from "@/lib/site";

export default function Home() {
  return (
    <div className="flex flex-col gap-10 px-5 pt-6 pb-16 sm:px-10 sm:pt-12">
      <h1 className="max-w-[14ch] font-display text-title font-extrabold text-balance">
        Find the second they swipe away
      </h1>
      {DEMO_ONLY ? <GetTheApp /> : <UploadZone />}
      <Demo />
      <p className="mt-6 max-w-[65ch] text-muted">
        Every curve is an estimate. It comes from hand-set rules about cuts, movement, sound, speech and
        on-screen text.{" "}
        {DEMO_ONLY ? (
          "They have not been checked against real viewers yet."
        ) : (
          <>
            The{" "}
            <Link href="/scoreboard" className="text-ink underline underline-offset-4">
              scoreboard
            </Link>{" "}
            shows how far it has been checked against real viewers.
          </>
        )}
      </p>
    </div>
  );
}

function GetTheApp() {
  return (
    <div className="max-w-[65ch] text-lg">
      <p>
        Viral or Dead predicts when viewers leave a short video, shows what it measured there, and tests a
        better cut. This page is a demo. To analyse your own reels, run the free app on your computer.
      </p>
      <a
        href={`${REPOSITORY}#quick-start`}
        className="mt-6 inline-block border border-ink bg-ink px-5 py-3 font-semibold text-ground"
      >
        Get the app on GitHub
      </a>
    </div>
  );
}
