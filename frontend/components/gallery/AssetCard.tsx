"use client";

import * as React from "react";
import { Download, Trash2, Film, Image as ImageIcon, Expand } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import type { Asset } from "@/lib/types";
import { formatBytes, formatMoney, relativeTime } from "@/lib/utils";

interface AssetCardProps {
  asset: Asset;
  onDelete: (asset: Asset) => void;
  onPreview: (asset: Asset) => void;
}

export function AssetCard({ asset, onDelete, onPreview }: AssetCardProps) {
  const [hover, setHover] = React.useState(false);
  const videoRef = React.useRef<HTMLVideoElement>(null);

  React.useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    if (hover) {
      v.play().catch(() => undefined);
    } else {
      v.pause();
      v.currentTime = 0;
    }
  }, [hover]);

  const isVideo = asset.kind === "video";
  const SourceBadge = (
    <Badge variant={asset.source === "uploaded" ? "secondary" : "accent"}>
      {asset.source === "uploaded" ? "Uploaded" : "Generated"}
    </Badge>
  );

  return (
    <Card
      className="group overflow-hidden flex flex-col"
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
    >
      <button
        type="button"
        onClick={() => onPreview(asset)}
        className="relative aspect-video bg-muted/40 overflow-hidden w-full text-left"
        aria-label={`Open ${asset.kind} preview`}
      >
        {isVideo ? (
          <video
            ref={videoRef}
            src={asset.url}
            className="absolute inset-0 w-full h-full object-cover"
            muted
            playsInline
            loop
            preload="metadata"
          />
        ) : (
          <img
            src={asset.url}
            alt={asset.prompt ?? asset.filename}
            className="absolute inset-0 w-full h-full object-cover"
            loading="lazy"
          />
        )}
        <div className="absolute top-2 left-2 flex gap-1.5">
          {SourceBadge}
          <Badge variant="outline" className="bg-background/80 backdrop-blur">
            {isVideo ? (
              <Film className="h-3 w-3 mr-1" />
            ) : (
              <ImageIcon className="h-3 w-3 mr-1" />
            )}
            {asset.kind}
          </Badge>
        </div>
      </button>

      <div className="p-3 flex flex-col gap-2 flex-1">
        {asset.prompt ? (
          <Tooltip>
            <TooltipTrigger asChild>
              <p className="text-xs line-clamp-2 text-foreground/80 leading-relaxed cursor-help">
                {asset.prompt}
              </p>
            </TooltipTrigger>
            <TooltipContent>{asset.prompt}</TooltipContent>
          </Tooltip>
        ) : (
          <p className="text-xs text-muted-foreground italic">No prompt</p>
        )}

        <div className="flex items-center justify-between text-[11px] text-muted-foreground">
          <span>{formatBytes(asset.size_bytes)}</span>
          <span>{relativeTime(asset.created_at)}</span>
        </div>
        <div className="flex items-center justify-between text-[11px] text-muted-foreground">
          <span>Estimated cost</span>
          <span>{formatMoney(asset.estimated_cost, asset.currency ?? "USD")}</span>
        </div>

        <div className="flex gap-2 mt-auto">
          <Button size="sm" variant="secondary" onClick={() => onPreview(asset)}>
            <Expand className="h-3.5 w-3.5 mr-1.5" />
            View
          </Button>
          <Button asChild size="sm" variant="outline" className="flex-1">
            <a href={asset.download_url} download>
              <Download className="h-3.5 w-3.5 mr-1.5" /> Download
            </a>
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => onDelete(asset)}
            aria-label="Delete"
          >
            <Trash2 className="h-3.5 w-3.5 text-destructive" />
          </Button>
        </div>
      </div>
    </Card>
  );
}
