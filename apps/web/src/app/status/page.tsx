import type { Metadata } from "next";

import { SystemCheck } from "@/components/system-check";

export const metadata: Metadata = { title: "System status | Viral or Dead" };

export default function StatusPage() {
  return <SystemCheck />;
}
