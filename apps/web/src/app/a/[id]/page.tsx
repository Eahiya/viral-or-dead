import type { Metadata } from "next";

import { Report } from "@/components/report";

export const metadata: Metadata = { title: "Report | Viral or Dead" };

export default async function ReportPage({ params }: PageProps<"/a/[id]">) {
  const { id } = await params;
  return <Report id={id} />;
}
