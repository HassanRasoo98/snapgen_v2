"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { HistoryJobRow } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { JobDetailDialog } from "./JobDetailDialog";

function preview(s: string | null, n = 80) {
  if (!s) return "—";
  return s.length <= n ? s : s.slice(0, n) + "…";
}

export function HistoryTable() {
  const { data, isLoading } = useQuery({
    queryKey: ["history", "jobs"],
    queryFn: () => api.history.jobs({ limit: 100 }),
  });
  const [sel, setSel] = React.useState<HistoryJobRow | null>(null);

  if (isLoading) {
    return <p className="text-sm text-muted-foreground">Loading history…</p>;
  }

  const items = data?.items ?? [];

  return (
    <>
      <div className="rounded-md border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>When</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Prompt</TableHead>
              <TableHead className="text-right">Cost</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="text-center text-muted-foreground">
                  No generations yet.
                </TableCell>
              </TableRow>
            ) : (
              items.map((row) => (
                <TableRow
                  key={row.id}
                  className="cursor-pointer"
                  onClick={() => setSel(row)}
                >
                  <TableCell className="text-xs whitespace-nowrap">
                    {row.started_at
                      ? new Date(row.started_at).toLocaleString()
                      : "—"}
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline">{row.kind}</Badge>
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant={
                        row.status === "done"
                          ? "default"
                          : row.status === "failed"
                            ? "destructive"
                            : "secondary"
                      }
                    >
                      {row.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="max-w-[240px] truncate text-muted-foreground">
                    {preview(row.prompt)}
                  </TableCell>
                  <TableCell className="text-right text-xs">
                    {row.estimated_cost != null
                      ? `${row.estimated_cost.toFixed(4)} ${row.currency ?? ""}`.trim()
                      : "—"}
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      <JobDetailDialog job={sel} open={!!sel} onOpenChange={(o) => !o && setSel(null)} />
    </>
  );
}
