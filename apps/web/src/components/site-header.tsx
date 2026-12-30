import Link from "next/link";

import { Wordmark } from "@/components/wordmark";

export function SiteHeader() {
  return (
    <header className="flex items-center justify-between gap-6 px-5 py-6 sm:px-10">
      <Link href="/" aria-label="Viral or Dead, home">
        <Wordmark />
      </Link>
      <Link href="/status" className="text-sm text-muted hover:text-ink">
        System status
      </Link>
    </header>
  );
}
