"use client";

import * as React from "react";
import type { SceneDoc } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { RefreshCw, SkipForward, Maximize2 } from "lucide-react";
import { cn } from "@/lib/utils";

const STATUS_COLORS: Record<string, string> = {
  pending: "bg-muted text-muted-foreground",
  keyframe_running: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300",
  keyframe_done: "bg-cyan-100 text-cyan-700 dark:bg-cyan-950 dark:text-cyan-300",
  clip_running: "bg-purple-100 text-purple-700 dark:bg-purple-950 dark:text-purple-300",
  ready: "bg-green-100 text-green-700 dark:bg-green-950 dark:text-green-300",
  failed: "bg-destructive/10 text-destructive",
  skipped: "bg-muted/60 text-muted-foreground line-through",
};

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending",
  keyframe_running: "Generating keyframe…",
  keyframe_done: "Keyframe ready",
  clip_running: "Generating clip…",
  ready: "Ready",
  failed: "Failed",
  skipped: "Skipped",
};

interface SceneRowProps {
  scene: SceneDoc;
  showActions?: boolean;
  onRegen?: (seq: number, stage: "keyframe" | "clip") => void;
  onSkip?: (seq: number) => void;
  onReplace?: (seq: number) => void;
}

export function SceneRow({
  scene,
  showActions = false,
  onRegen,
  onSkip,
  onReplace,
}: SceneRowProps) {
  const statusColor = STATUS_COLORS[scene.status] ?? "bg-muted text-muted-foreground";
  const statusLabel = STATUS_LABELS[scene.status] ?? scene.status;
  const [lightbox, setLightbox] = React.useState<{ type: "image" | "video"; url: string } | null>(null);

  return (
    <>
    <div
      className={cn(
        "flex flex-col sm:flex-row gap-3 p-3 rounded-lg border",
        scene.status === "failed" && "border-destructive/30 bg-destructive/5",
      )}
    >
      {/* Sequence badge */}
      <div className="flex items-start gap-2 shrink-0">
        <span className="grid place-items-center h-7 w-7 rounded-full bg-secondary text-xs font-semibold shrink-0">
          {scene.seq}
        </span>
        <span className="text-xs uppercase tracking-wide text-muted-foreground font-medium pt-1">
          {scene.role}
        </span>
      </div>

      {/* Keyframe thumbnail */}
      {scene.keyframe_url ? (
        <button
          type="button"
          className="relative group h-16 w-24 rounded border shrink-0 overflow-hidden focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          onClick={() => setLightbox({ type: "image", url: scene.keyframe_url! })}
          title="Click to enlarge"
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={scene.keyframe_url}
            alt={`Scene ${scene.seq} keyframe`}
            className="h-full w-full object-cover"
          />
          <div className="absolute inset-0 bg-black/0 group-hover:bg-black/30 transition-colors flex items-center justify-center">
            <Maximize2 className="h-4 w-4 text-white opacity-0 group-hover:opacity-100 transition-opacity" />
          </div>
        </button>
      ) : (
        <div className="h-16 w-24 rounded border bg-muted/50 flex items-center justify-center shrink-0">
          <span className="text-xs text-muted-foreground">No keyframe</span>
        </div>
      )}

      {/* Details */}
      <div className="flex-1 min-w-0 space-y-1">
        <p className="text-sm font-medium leading-snug line-clamp-2">
          {scene.visual_brief || "—"}
        </p>
        {scene.on_screen_text && (
          <p className="text-xs text-muted-foreground">
            Text: <span className="font-medium">{scene.on_screen_text}</span>
          </p>
        )}
        <div className="flex flex-wrap gap-1.5 items-center">
          <Badge variant="outline" className="text-[10px]">
            {scene.provider} · {scene.duration_seconds}s
          </Badge>
          <span className={cn("text-[10px] px-1.5 py-0.5 rounded-full font-medium", statusColor)}>
            {statusLabel}
          </span>
          {scene.error && (
            <span className="text-[10px] text-destructive truncate max-w-[200px]">
              {scene.error}
            </span>
          )}
        </div>
      </div>

      {/* Clip preview */}
      {scene.clip_url ? (
        <button
          type="button"
          className="relative group h-16 w-28 rounded border shrink-0 overflow-hidden bg-black focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          onClick={() => setLightbox({ type: "video", url: scene.clip_url! })}
          title="Click to enlarge"
        >
          <video
            src={scene.clip_url}
            muted
            className="h-full w-full object-cover"
          />
          <div className="absolute inset-0 bg-black/0 group-hover:bg-black/40 transition-colors flex items-center justify-center">
            <Maximize2 className="h-4 w-4 text-white opacity-0 group-hover:opacity-100 transition-opacity" />
          </div>
        </button>
      ) : null}

      {/* Actions column */}
      {(onRegen || onSkip) && (
        <div className="flex flex-col gap-1 shrink-0">
          {/* Keyframe regen: always available when a keyframe exists */}
          {scene.status === "keyframe_done" && onRegen && (
            <>
              <Button
                size="sm"
                variant="outline"
                className="h-7 text-xs"
                onClick={() => onRegen(scene.seq, "keyframe")}
              >
                <RefreshCw className="h-3 w-3 mr-1" />
                Regen KF
              </Button>
              {showActions && (
                <Button
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs"
                  onClick={() => onRegen(scene.seq, "clip")}
                >
                  <RefreshCw className="h-3 w-3 mr-1" />
                  Regen Clip
                </Button>
              )}
            </>
          )}

          {/* Clip-stage and failure actions */}
          {showActions && scene.status === "failed" && (
            <>
              <Button
                size="sm"
                variant="outline"
                className="h-7 text-xs"
                onClick={() => onRegen?.(scene.seq, "keyframe")}
              >
                <RefreshCw className="h-3 w-3 mr-1" />
                Retry KF
              </Button>
              <Button
                size="sm"
                variant="outline"
                className="h-7 text-xs"
                onClick={() => onRegen?.(scene.seq, "clip")}
              >
                <RefreshCw className="h-3 w-3 mr-1" />
                Retry Clip
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="h-7 text-xs"
                onClick={() => onSkip?.(scene.seq)}
              >
                <SkipForward className="h-3 w-3 mr-1" />
                Skip
              </Button>
            </>
          )}
          {showActions && scene.status === "ready" && (
            <Button
              size="sm"
              variant="outline"
              className="h-7 text-xs"
              onClick={() => onRegen?.(scene.seq, "clip")}
            >
              <RefreshCw className="h-3 w-3 mr-1" />
              Regen
            </Button>
          )}
        </div>
      )}
    </div>

    {/* Lightbox */}
    <Dialog open={!!lightbox} onOpenChange={(o) => !o && setLightbox(null)}>
      <DialogContent className="max-w-4xl p-0 overflow-hidden bg-black border-0">
        <DialogHeader className="sr-only">
          <DialogTitle>Scene {scene.seq} preview</DialogTitle>
        </DialogHeader>
        {lightbox?.type === "image" && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={lightbox.url}
            alt={`Scene ${scene.seq} keyframe`}
            className="w-full h-auto max-h-[85vh] object-contain"
          />
        )}
        {lightbox?.type === "video" && (
          <video
            src={lightbox.url}
            controls
            autoPlay
            className="w-full h-auto max-h-[85vh]"
          />
        )}
      </DialogContent>
    </Dialog>
    </>
  );
}
