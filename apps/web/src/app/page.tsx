import { UploadZone } from "@/components/upload-zone";

export default function Home() {
  return (
    <div className="flex grow flex-col gap-10 px-5 pt-6 pb-10 sm:px-10 sm:pt-12">
      <h1 className="max-w-[14ch] font-display text-title font-extrabold text-balance">
        Find the second they swipe away
      </h1>
      <UploadZone />
      <p className="max-w-[65ch] text-muted">
        The curve you get is a heuristic estimate. It comes from hand-set rules about cuts, movement,
        sound, speech and on-screen text, and has not been tested against real viewers yet.
      </p>
    </div>
  );
}
