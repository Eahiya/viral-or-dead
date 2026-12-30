import Link from "next/link";

import { UploadZone } from "@/components/upload-zone";

export default function Home() {
  return (
    <div className="flex grow flex-col gap-10 px-5 pt-6 pb-10 sm:px-10 sm:pt-12">
      <h1 className="max-w-[14ch] font-display text-title font-extrabold text-balance">
        Find the second they swipe away
      </h1>
      <UploadZone />
      <p className="max-w-[65ch] text-muted">
        The curve you get is an estimate. It comes from hand-set rules about cuts, movement, sound, speech
        and on-screen text. The{" "}
        <Link href="/scoreboard" className="text-ink underline underline-offset-4">
          scoreboard
        </Link>{" "}
        shows how far it has been checked against real viewers.
      </p>
    </div>
  );
}
