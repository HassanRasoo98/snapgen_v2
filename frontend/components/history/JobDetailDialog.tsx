"use client";

import Link from "next/link";
import type { HistoryJobRow } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

function fmtCost(row: HistoryJobRow) {
  if (row.estimated_cost == null) return "—";
  const c = row.currency ?? "";
  return `${row.estimated_cost.toFixed(4)} ${c}`.trim();
}

export function JobDetailDialog({
  job,
  open,
  onOpenChange,
}: {
  job: HistoryJobRow | null;
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  if (!job) return null;
  const settings = job.settings && typeof job.settings === "object" ? job.settings : {};

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 flex-wrap">
            <span>Generation</span>
            <Badge variant="secondary">{job.kind}</Badge>
            <Badge
              variant={
                job.status === "done"
                  ? "default"
                  : job.status === "failed"
                    ? "destructive"
                    : "outline"
              }
            >
              {job.status}
            </Badge>
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-3 text-sm">
          <div>
            <div className="text-xs font-medium text-muted-foreground">Prompt</div>
            <p className="whitespace-pre-wrap mt-1">{job.prompt || "—"}</p>
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            <div>
              <span className="text-muted-foreground">Model</span>
              <div className="font-mono truncate">{job.model || "—"}</div>
            </div>
            <div>
              <span className="text-muted-foreground">Est. cost</span>
              <div>{fmtCost(job)}</div>
            </div>
            <div>
              <span className="text-muted-foreground">Tokens</span>
              <div>
                in {job.input_tokens ?? "—"} / out {job.output_tokens ?? "—"} / Σ{" "}
                {job.total_tokens ?? "—"}
              </div>
            </div>
            <div>
              <span className="text-muted-foreground">Timing</span>
              <div className="text-[11px]">
                {job.started_at && new Date(job.started_at).toLocaleString()}
                {job.finished_at && (
                  <>
                    <br />
                    → {new Date(job.finished_at).toLocaleString()}
                  </>
                )}
              </div>
            </div>
          </div>
          {Object.keys(settings).length > 0 && (
            <div>
              <div className="text-xs font-medium text-muted-foreground">Settings</div>
              <pre className="mt-1 text-[11px] bg-muted/50 rounded-md p-2 overflow-x-auto">
                {JSON.stringify(settings, null, 2)}
              </pre>
            </div>
          )}
          {job.error && (
            <div>
              <div className="text-xs font-medium text-destructive">Error</div>
              <p className="text-destructive whitespace-pre-wrap mt-1">{job.error}</p>
            </div>
          )}
          {job.asset && (
            <div className="space-y-2 border-t pt-3">
              <div className="text-xs font-medium text-muted-foreground">Result</div>
              {job.asset.kind === "image" ? (
                <div className="rounded-md overflow-hidden border bg-muted flex items-center justify-center max-h-48">
                  <img
                    src={job.asset.url}
                    alt=""
                    className="max-h-48 w-auto object-contain"
                  />
                </div>
              ) : (
                <video
                  src={job.asset.url}
                  controls
                  className="w-full max-h-48 rounded-md border bg-black"
                />
              )}
              <Button asChild variant="outline" size="sm">
                <a href={job.asset.download_url} download>
                  Download
                </a>
              </Button>
              <Button asChild variant="ghost" size="sm">
                <Link href="/gallery/">Open gallery</Link>
              </Button>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
