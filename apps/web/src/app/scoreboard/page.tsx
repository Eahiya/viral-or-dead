import type { Metadata } from "next";

import { Scoreboard } from "@/components/scoreboard";

export const metadata: Metadata = { title: "Scoreboard | Viral or Dead" };

export default function ScoreboardPage() {
  return <Scoreboard />;
}
