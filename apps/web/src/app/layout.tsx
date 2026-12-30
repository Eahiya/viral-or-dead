import "@fontsource-variable/anybody/standard.css";
import "@fontsource-variable/schibsted-grotesk/index.css";
import "@fontsource/commit-mono/400.css";
import "./globals.css";

import type { Metadata } from "next";

import { SiteHeader } from "@/components/site-header";

export const metadata: Metadata = {
  title: "Viral or Dead",
  description: "Predicts the second viewers will swipe away from a short video, and shows why.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col">
        <SiteHeader />
        <main className="flex grow flex-col">{children}</main>
      </body>
    </html>
  );
}
