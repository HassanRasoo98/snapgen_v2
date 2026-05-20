"use client";

import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { Asset } from "@/lib/types";
import { formatMoney } from "@/lib/utils";

interface PreviewDialogProps {
  asset: Asset | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function PreviewDialog({ asset, open, onOpenChange }: PreviewDialogProps) {
  const isVideo = asset?.kind === "video";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-5xl p-4 sm:p-6">
        <DialogHeader>
          <DialogTitle>{isVideo ? "Video preview" : "Image preview"}</DialogTitle>
          <DialogDescription>
            View your media in full size without downloading.
          </DialogDescription>
        </DialogHeader>

        {!asset ? null : (
          <div className="space-y-3">
            <div className="rounded-md border bg-muted/30 overflow-hidden max-h-[70vh]">
              {isVideo ? (
                <video
                  src={asset.url}
                  controls
                  autoPlay
                  className="w-full h-auto max-h-[70vh]"
                />
              ) : (
                <img
                  src={asset.url}
                  alt={asset.prompt ?? asset.filename}
                  className="w-full h-auto object-contain max-h-[70vh]"
                />
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs text-muted-foreground">
                Estimated cost: {formatMoney(asset.estimated_cost, asset.currency ?? "USD")}
              </div>
              <Button asChild>
                <a href={asset.download_url} download>
                  <Download className="h-4 w-4 mr-2" />
                  Download
                </a>
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
