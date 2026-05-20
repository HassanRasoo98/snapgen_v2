"use client";

import * as React from "react";
import type { ProjectDoc } from "@/lib/types";
import { SceneRow } from "./SceneRow";
import { FailureRecovery } from "./FailureRecovery";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Download, Loader2, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

const STEPS = [
  { key: "plan", label: "Plan", description: "Review the shot list" },
  { key: "keyframes", label: "Keyframes", description: "AI-generated scene stills" },
  { key: "clips", label: "Clips", description: "Video generation per scene" },
  { key: "final", label: "Final", description: "Stitched video" },
];

function activeStep(status: string): number {
  if (["drafting", "planned", "approved"].includes(status)) return 0;
  if (["keyframes", "keyframes_done"].includes(status)) return 1;
  if (["clips", "clips_done"].includes(status)) return 2;
  if (["stitching", "done", "failed"].includes(status)) return 3;
  return 0;
}

interface StepperProps {
  project: ProjectDoc;
  onApproveKeyframes: () => void;
  onApproveClips: () => void;
  onRetry: (seq: number, stage: "keyframe" | "clip") => void;
  onSkip: (seq: number) => void;
  isApproving?: boolean;
  isRetrying?: boolean;
}

export function Stepper({
  project,
  onApproveKeyframes,
  onApproveClips,
  onRetry,
  onSkip,
  isApproving,
  isRetrying,
}: StepperProps) {
  const step = activeStep(project.status);
  const failedScenes = (project.scenes || []).filter((s) => s.status === "failed");
  const running =
    project.status !== "done" &&
    project.status !== "failed" &&
    !["planned", "keyframes_done", "clips_done"].includes(project.status);

  return (
    <div className="space-y-6">
      {/* Step header */}
      <div className="flex items-center gap-0 overflow-x-auto pb-1">
        {STEPS.map((s, i) => {
          const done = i < step;
          const active = i === step;
          const future = i > step;
          return (
            <React.Fragment key={s.key}>
              <div className="flex flex-col items-center gap-1 shrink-0">
                <div
                  className={cn(
                    "h-8 w-8 rounded-full flex items-center justify-center text-xs font-semibold border-2",
                    done && "border-primary bg-primary text-primary-foreground",
                    active && "border-primary bg-background text-primary",
                    future && "border-border bg-background text-muted-foreground",
                  )}
                >
                  {active && running ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    i + 1
                  )}
                </div>
                <div className="text-center">
                  <div
                    className={cn(
                      "text-[11px] font-medium",
                      active ? "text-primary" : future ? "text-muted-foreground" : "text-foreground",
                    )}
                  >
                    {s.label}
                  </div>
                  <div className="text-[10px] text-muted-foreground hidden sm:block">
                    {s.description}
                  </div>
                </div>
              </div>
              {i < STEPS.length - 1 && (
                <div
                  className={cn(
                    "flex-1 h-0.5 mb-8 min-w-4",
                    i < step ? "bg-primary" : "bg-border",
                  )}
                />
              )}
            </React.Fragment>
          );
        })}
      </div>

      {/* Step 0: Plan review */}
      {step === 0 && (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold">Shot List</h3>
          {(project.scenes || []).map((scene) => (
            <SceneRow key={scene.seq} scene={scene} />
          ))}
        </div>
      )}

      {/* Step 1: Keyframes */}
      {step === 1 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Keyframes</h3>
            {project.status === "keyframes_done" && (
              <Button
                size="sm"
                onClick={onApproveKeyframes}
                disabled={isApproving || failedScenes.length > 0}
              >
                {isApproving ? (
                  <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5 mr-1.5" />
                )}
                Approve & start clips
              </Button>
            )}
          </div>
          {failedScenes.length > 0 && (
            <FailureRecovery
              failedScenes={failedScenes}
              onRetry={onRetry}
              onSkip={onSkip}
              isLoading={isRetrying}
            />
          )}
          {(project.scenes || []).map((scene) => (
            <SceneRow
              key={scene.seq}
              scene={scene}
              showActions={project.status === "keyframes_done"}
              onRegen={onRetry}
              onSkip={onSkip}
            />
          ))}
        </div>
      )}

      {/* Step 2: Clips */}
      {step === 2 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold">Clips</h3>
            {project.status === "clips_done" && (
              <Button
                size="sm"
                onClick={onApproveClips}
                disabled={isApproving || failedScenes.length > 0}
              >
                {isApproving ? (
                  <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5 mr-1.5" />
                )}
                Approve & stitch
              </Button>
            )}
          </div>
          {failedScenes.length > 0 && (
            <FailureRecovery
              failedScenes={failedScenes}
              onRetry={onRetry}
              onSkip={onSkip}
              isLoading={isRetrying}
            />
          )}
          {(project.scenes || []).map((scene) => (
            <SceneRow
              key={scene.seq}
              scene={scene}
              showActions={project.status === "clips_done"}
              onRegen={onRetry}
              onSkip={onSkip}
            />
          ))}
        </div>
      )}

      {/* Step 3: Final */}
      {step === 3 && (
        <div className="space-y-4">
          {project.status === "done" && project.final_url ? (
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
          ) : project.status === "stitching" ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Stitching video…
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              Stitching will start once clips are approved.
            </p>
          )}
          <div className="space-y-2">
            <h3 className="text-sm font-semibold">Scenes</h3>
            {(project.scenes || []).map((scene) => (
              <SceneRow key={scene.seq} scene={scene} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
