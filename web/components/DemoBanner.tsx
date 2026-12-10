"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

// Shown when the server runs on synthetic sample data, so nobody mistakes it for real findings.
export function DemoBanner() {
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    api.meta().then((m) => setDemo(m.demo)).catch(() => setDemo(false));
  }, []);
  if (!demo) return null;
  return (
    <div className="demo-banner" role="status">
      Demo data: the reports on this site are generated samples, not real incidents.
    </div>
  );
}
