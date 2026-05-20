"use client";

import * as React from "react";
import type { ProjectDoc, SceneDoc } from "@/lib/types";
import { SceneRow } from "./SceneRow";
import { FailureRecovery } from "./FailureRecovery";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Download, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

const STAGE_LABELS = [
  { key: "plan", label: "Plan" },
  { key: "keyframes", label: "Keyframes" },
  { key: "clips", label: "Clips" },
  { key: "stitch", label: "Final" },
];

function stageIndex(status: string): number {
  if (["drafting", "planned"].includes(status)) return 0;
  if (["approved", "keyframes"].includes(status)) return 1;
  if (["keyframes_done", "clips"].includes(status)) return 2;
  if (["clips_done", "stitching", "done"].includes(status)) return 3;
  return 0;
}

interface AutoProgressProps {
  project: ProjectDoc;
  onRetry: (seq: number, stage: "keyframe" | "clip") => void;
  onSkip: (seq: number) => void;
  isRetrying?: boolean;
}

export function AutoProgress({ project, onRetry, onSkip, isRetrying }: AutoProgressProps) {
  const activeStage = stageIndex(project.status);
  const failedScenes = (project.scenes || []).filter((s) => s.status === "failed");

  return (
    <div className="space-y-6">
      {/* Stage progress bar */}
      <div className="flex items-center gap-0">
        {STAGE_LABELS.map((stage, i) => {
          const done = i < activeStage;
          const active = i === activeStage;
          const future = i > activeStage;
          return (
            <React.Fragment key={stage.key}>
              <div className="flex flex-col items-center gap-1">
                <div
                  className={cn(
                    "h-8 w-8 rounded-full flex items-center justify-center text-xs font-semibold border-2",
                    done && "border-primary bg-primary text-primary-foreground",
                    active && "border-primary bg-background text-primary",
                    future && "border-border bg-background text-muted-foreground",
                  )}
                >
                  {active && project.status !== "done" && project.status !== "failed" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    i + 1
                  )}
                </div>
                <span
                  className={cn(
                    "text-[10px] font-medium",
                    active ? "text-primary" : future ? "text-muted-foreground" : "text-foreground",
                  )}
                >
                  {stage.label}
                </span>
              </div>
              {i < STAGE_LABELS.length - 1 && (
                <div
                  className={cn(
                    "flex-1 h-0.5 mb-5",
                    i < activeStage ? "bg-primary" : "bg-border",
                  )}
                />
              )}
            </React.Fragment>
          );
        })}
      </div>

      {/* Final video */}
      {project.status === "done" && project.final_url && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Final Video</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <video
              src={project.final_url}
              controls
              className="w-full rounded-md border bg-black max-h-80"
            />
            <Button asChild size="sm" variant="outline">
              <a href={project.final_url} download>
                <Download className="h-3.5 w-3.5 mr-1.5" />
                Download
              </a>
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Failure recovery */}
      {failedScenes.length > 0 && (
        <FailureRecovery
          failedScenes={failedScenes}
          onRetry={onRetry}
          onSkip={onSkip}
          isLoading={isRetrying}
        />
      )}

      {/* Scene status table */}
      <div className="space-y-2">
        <h3 className="text-sm font-semibold">Scenes</h3>
        {(project.scenes || []).map((scene) => (
          <SceneRow
            key={scene.seq}
            scene={scene}
            showActions={scene.status === "failed"}
            onRegen={onRetry}
            onSkip={onSkip}
          />
        ))}
      </div>
    </div>
  );
}
