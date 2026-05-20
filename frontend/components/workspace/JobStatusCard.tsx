"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, Download, Loader2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useJob } from "@/lib/hooks";
import type { AssetKind } from "@/lib/types";
import { formatMoney } from "@/lib/utils";

interface JobStatusCardProps {
  jobId: string;
  kind: AssetKind;
  onDone?: () => void;
}

export function JobStatusCard({ jobId, kind, onDone }: JobStatusCardProps) {
  const { data: job } = useJob(jobId);
  const calledOnDone = React.useRef(false);

  React.useEffect(() => {
    if (job?.status === "done" && !calledOnDone.current) {
      calledOnDone.current = true;
      onDone?.();
    }
  }, [job?.status, onDone]);

  if (!job) {
    return (
      <Card>
        <CardContent className="p-6 flex items-center gap-3 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Connecting…
        </CardContent>
      </Card>
    );
  }

  if (job.status === "pending" || job.status === "running") {
    return (
      <Card>
        <CardContent className="p-6 flex items-center gap-3">
          <Loader2 className="h-5 w-5 animate-spin text-primary" />
          <div>
            <div className="text-sm font-medium">
              {kind === "image" ? "Generating image…" : "Generating video…"}
            </div>
            <div className="text-xs text-muted-foreground">
              {kind === "video"
                ? "Veo runs take 30–120 seconds. Hang tight."
                : "Should be ready in a few seconds."}
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (job.status === "failed") {
    return (
      <Card className="border-destructive/50">
        <CardContent className="p-6 flex items-start gap-3">
          <XCircle className="h-5 w-5 text-destructive mt-0.5" />
          <div className="flex-1">
            <div className="text-sm font-medium">Generation failed</div>
            <div className="text-xs text-muted-foreground break-words">
              {job.error || "Unknown error"}
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  // done
  const fileUrl = job.asset_id ? `/api/assets/${job.asset_id}/file` : null;
  const downloadUrl = job.asset_id
    ? `/api/assets/${job.asset_id}/download`
    : null;

  return (
    <Card>
      <CardContent className="p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-medium">
          <CheckCircle2 className="h-4 w-4 text-primary" />
          {kind === "image" ? "Image ready" : "Video ready"}
        </div>
        <div className="rounded-md overflow-hidden bg-muted/50 border">
          {fileUrl && kind === "image" && (
            <img
              src={fileUrl}
              alt="Generated"
              className="w-full h-auto object-contain max-h-[60vh]"
            />
          )}
          {fileUrl && kind === "video" && (
            <video
              src={fileUrl}
              controls
              className="w-full h-auto max-h-[60vh]"
              autoPlay
              muted
              loop
            />
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="w-full rounded-md border bg-muted/30 px-3 py-2 text-xs">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-muted-foreground">
              <span>
                Estimated cost:{" "}
                {formatMoney(job.estimated_cost, job.currency ?? "USD")}
              </span>
            </div>
          </div>
          {downloadUrl && (
            <Button asChild>
              <a href={downloadUrl} download>
                <Download className="h-4 w-4 mr-2" /> Download
              </a>
            </Button>
          )}
          <Button asChild variant="outline">
            <Link href="/gallery">View in gallery</Link>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
