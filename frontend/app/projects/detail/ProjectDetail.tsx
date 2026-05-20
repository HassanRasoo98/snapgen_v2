"use client";

import * as React from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { useProject } from "@/lib/hooks";
import { CostGate } from "@/components/projects/CostGate";
import { AutoProgress } from "@/components/projects/AutoProgress";
import { Stepper } from "@/components/projects/Stepper";
import { Button } from "@/components/ui/button";
import { Loader2, ArrowLeft, Trash2 } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import Link from "next/link";

export default function ProjectDetail() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const qc = useQueryClient();
  const projectId = searchParams.get("id") ?? "";

  const { data: project, isLoading, isError } = useProject(projectId);
  const [confirmDelete, setConfirmDelete] = React.useState(false);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["project", projectId] });
    qc.invalidateQueries({ queryKey: ["projects"] });
  };

  const approve = useMutation({
    mutationFn: () => api.projects.approve(projectId),
    onSuccess: (p) => {
      qc.setQueryData(["project", projectId], p);
      invalidate();
      toast.success("Project approved — generation started");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed to approve"),
  });

  const regenScene = useMutation({
    mutationFn: ({ seq, stage }: { seq: number; stage: "keyframe" | "clip" }) =>
      api.projects.regenScene(projectId, seq, stage),
    onSuccess: (p) => {
      qc.setQueryData(["project", projectId], p);
      toast.success("Regeneration started");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });

  const approveKeyframes = useMutation({
    mutationFn: () => api.projects.approveKeyframes(projectId),
    onSuccess: (p) => {
      qc.setQueryData(["project", projectId], p);
      toast.success("Keyframes approved — clip generation started");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed to start clips"),
  });

  const stitch = useMutation({
    mutationFn: () => api.projects.stitch(projectId),
    onSuccess: (p) => {
      qc.setQueryData(["project", projectId], p);
      toast.success("Stitching started");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed to stitch"),
  });

  const deleteProject = useMutation({
    mutationFn: () => api.projects.delete(projectId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast.success("Project deleted");
      router.replace("/projects/");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed to delete"),
  });

  const handleRetry = (seq: number, stage: "keyframe" | "clip") => {
    regenScene.mutate({ seq, stage });
  };

  const skipScene = useMutation({
    mutationFn: (seq: number) => api.projects.skipScene(projectId, seq),
    onSuccess: (p) => {
      qc.setQueryData(["project", projectId], p);
      toast.info("Scene skipped");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed to skip scene"),
  });

  const handleSkip = (seq: number) => {
    skipScene.mutate(seq);
  };

  if (isLoading) {
    return (
      <div className="container py-8">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading project…
        </div>
      </div>
    );
  }

  if (isError || !project) {
    return (
      <div className="container py-8 space-y-4">
        <p className="text-sm text-destructive">Project not found.</p>
        <Button asChild variant="outline" size="sm">
          <Link href="/projects/">
            <ArrowLeft className="h-3.5 w-3.5 mr-1.5" />
            Back to projects
          </Link>
        </Button>
      </div>
    );
  }

  const status = project.status;
  const isPlanned = status === "planned";
  const mode = project.mode;

  return (
    <div className="container py-8 space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Button asChild variant="ghost" size="sm" className="-ml-2">
              <Link href="/projects/">
                <ArrowLeft className="h-4 w-4" />
              </Link>
            </Button>
            <h1 className="text-xl font-semibold tracking-tight">Project</h1>
          </div>
          <p className="text-sm text-muted-foreground line-clamp-2">
            {project.brief.prompt}
          </p>
          <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
            <span>{project.brief.target_duration_seconds}s</span>
            <span>·</span>
            <span>{project.brief.aspect_ratio}</span>
            <span>·</span>
            <span className="capitalize">{mode} mode</span>
            {project.estimated_cost != null && (
              <>
                <span>·</span>
                <span>Est. ${project.estimated_cost.toFixed(2)} {project.currency}</span>
              </>
            )}
          </div>
        </div>

        <Button
          variant="ghost"
          size="sm"
          className="text-destructive hover:text-destructive shrink-0"
          onClick={() => setConfirmDelete(true)}
        >
          <Trash2 className="h-4 w-4 mr-1.5" />
          Delete
        </Button>
      </div>

      {/* Main content: branch on status */}
      {isPlanned ? (
        <div className="space-y-2">
          <h2 className="text-base font-semibold">Review shot list &amp; cost</h2>
          <p className="text-sm text-muted-foreground">
            The AI has planned your video. Review the shot list and estimated cost, then approve to
            start generation.
          </p>
          <CostGate
            project={project}
            onApprove={() => approve.mutate()}
            onCancel={() => router.push("/projects/")}
            isApproving={approve.isPending}
          />
        </div>
      ) : mode === "manual" ? (
        <Stepper
          project={project}
          onApproveKeyframes={() => approveKeyframes.mutate()}
          onApproveClips={() => stitch.mutate()}
          onRetry={handleRetry}
          onSkip={handleSkip}
          isApproving={approveKeyframes.isPending || stitch.isPending}
          isRetrying={regenScene.isPending}
        />
      ) : (
        <AutoProgress
          project={project}
          onRetry={handleRetry}
          onSkip={handleSkip}
          isRetrying={regenScene.isPending}
        />
      )}

      {/* Delete confirmation dialog */}
      <Dialog open={confirmDelete} onOpenChange={(o) => !o && setConfirmDelete(false)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete project?</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            This deletes the project and all associated scene assets. This cannot be undone.
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmDelete(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={deleteProject.isPending}
              onClick={() => {
                deleteProject.mutate();
                setConfirmDelete(false);
              }}
            >
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
