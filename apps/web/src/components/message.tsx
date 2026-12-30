import Link from "next/link";
import type { ReactNode } from "react";

import { BEAT } from "@/components/pulse-monitor";

type Props = {
  title: string;
  text?: string;
  /** A link back to the upload page, with this label. */
  action?: string;
  loading?: boolean;
  children?: ReactNode;
};

export function HomeLink({ children }: { children: ReactNode }) {
  return (
    <Link href="/" className="border border-ink px-5 py-3 font-semibold">
      {children}
    </Link>
  );
}

/** A whole screen with one thing to say: loading, empty, or gone wrong. */
export function Message({ title, text, action, loading, children }: Props) {
  return (
    <div className="px-5 pt-6 pb-16 sm:px-10 sm:pt-12">
      <div role="status">
        <h1 className="font-display text-title font-extrabold text-balance">{title}</h1>
        {text && <p className="mt-6 max-w-[60ch] text-lg text-muted">{text}</p>}
      </div>
      {loading && (
        <svg
          aria-hidden
          viewBox="0 0 100 120"
          preserveAspectRatio="none"
          className="mt-10 h-24 w-64 animate-trace-loop"
        >
          <path
            d={BEAT}
            fill="none"
            strokeWidth="2.5"
            strokeLinejoin="round"
            vectorEffect="non-scaling-stroke"
            className="stroke-ink"
          />
        </svg>
      )}
      {(action || children) && (
        <div className="mt-8 flex flex-wrap items-start gap-4">
          {children}
          {action && <HomeLink>{action}</HomeLink>}
        </div>
      )}
    </div>
  );
}
