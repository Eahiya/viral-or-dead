import Link from "next/link";

import { Wordmark } from "@/components/wordmark";

const LINKS = [
  { href: "/reels", name: "My reels" },
  { href: "/scoreboard", name: "Scoreboard" },
  { href: "/status", name: "System status" },
];

export function SiteHeader() {
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-6 sm:px-10">
      <Link href="/" aria-label="Viral or Dead, home">
        <Wordmark />
      </Link>
      <nav aria-label="Main" className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
        {LINKS.map(({ href, name }) => (
          <Link key={href} href={href} className="py-1 hover:text-ink">
            {name}
          </Link>
        ))}
      </nav>
    </header>
  );
}
