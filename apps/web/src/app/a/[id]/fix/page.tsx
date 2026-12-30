import type { Metadata } from "next";

import { Compare } from "@/components/compare";

export const metadata: Metadata = { title: "New cut | Viral or Dead" };

export default async function FixPage({ params }: PageProps<"/a/[id]/fix">) {
  const { id } = await params;
  return <Compare id={id} />;
}
