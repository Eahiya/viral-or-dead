import type { Metadata } from "next";

import { Reels } from "@/components/reels";

export const metadata: Metadata = { title: "My reels | Viral or Dead" };

export default function ReelsPage() {
  return <Reels />;
}
