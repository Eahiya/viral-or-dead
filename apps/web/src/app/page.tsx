import { SystemCheck } from "@/components/system-check";
import { Wordmark } from "@/components/wordmark";

export default function Home() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="px-5 py-6 sm:px-10">
        <Wordmark />
      </header>
      <main className="flex grow flex-col">
        <SystemCheck />
      </main>
    </div>
  );
}
