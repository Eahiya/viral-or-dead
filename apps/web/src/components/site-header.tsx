"use client";

import Link from "next/link";

import { Wordmark } from "@/components/wordmark";
import { logOut } from "@/lib/api";
import { useSession } from "@/lib/session";
import { DEMO_ONLY, REPOSITORY } from "@/lib/site";

const LINKS = [
  { href: "/reels", name: "My reels", open: false },
  { href: "/scoreboard", name: "Scoreboard", open: true },
  { href: "/status", name: "System status", open: false },
];

export function SiteHeader() {
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-5 py-6 sm:px-10">
      <Link href="/" aria-label="Viral or Dead, home">
        <Wordmark />
      </Link>
      {DEMO_ONLY ? (
        <nav aria-label="Main" className="text-sm text-muted">
          <a href={REPOSITORY} className="py-1 hover:text-ink">
            GitHub
          </a>
        </nav>
      ) : (
        <Menu />
      )}
    </header>
  );
}

function Menu() {
  const { who, login } = useSession();
  const links = LINKS.filter(({ open }) => open || who !== "visitor");
  return (
    <nav
      aria-label="Main"
      className={`flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted ${who ? "" : "invisible"}`}
    >
      {links.map(({ href, name }) => (
        <Link key={href} href={href} className="py-1 hover:text-ink">
          {name}
        </Link>
      ))}
      {who === "visitor" && (
        <Link href="/login" className="py-1 hover:text-ink">
          Log in
        </Link>
      )}
      {who === "owner" && login && (
        <button
          type="button"
          onClick={async () => {
            // A full page load, so that nothing private stays on the screen.
            if ((await logOut()).length === 0) window.location.assign("/");
          }}
          className="cursor-pointer py-1 hover:text-ink"
        >
          Log out
        </button>
      )}
    </nav>
  );
}
