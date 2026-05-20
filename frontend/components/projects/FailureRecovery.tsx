"use client";

import * as React from "react";
import type { SceneDoc } from "@/lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { AlertTriangle, RefreshCw, SkipForward } from "lucide-react";
import { SceneRow } from "./SceneRow";

interface FailureRecoveryProps {
  failedScenes: SceneDoc[];
  onRetry: (seq: number, stage: "keyframe" | "clip") => void;
  onSkip: (seq: number) => void;
  isLoading?: boolean;
}

export function FailureRecovery({
  failedScenes,
  onRetry,
  onSkip,
  isLoading,
}: FailureRecoveryProps) {
  if (failedScenes.length === 0) return null;

  return (
    <Card className="border-destructive/40">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-base text-destructive">
          <AlertTriangle className="h-4 w-4" />
          {failedScenes.length} scene{failedScenes.length > 1 ? "s" : ""} failed
        </CardTitle>
        <p className="text-sm text-muted-foreground">
          Review the failed scenes below. You can retry generation, or skip a scene to exclude it
          from the final video.
        </p>
      </CardHeader>
      <CardContent className="space-y-2">
        {failedScenes.map((scene) => (
          <SceneRow
            key={scene.seq}
            scene={scene}
            showActions
            onRegen={(seq, stage) => onRetry(seq, stage)}
            onSkip={onSkip}
          />
        ))}
      </CardContent>
    </Card>
  );
}
