"use client";

import { HistoryTable } from "@/components/history/HistoryTable";

export default function HistoryPage() {
  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">History</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Your generation jobs, prompts, usage, and results. Click a row for full detail.
        </p>
      </div>
      <HistoryTable />
    </div>
  );
}
