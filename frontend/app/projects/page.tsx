"use client";

import * as React from "react";
import Link from "next/link";
import { useProjects } from "@/lib/hooks";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Plus, Film, Loader2 } from "lucide-react";
import type { ProjectDoc, ProjectStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS_COLORS: Record<ProjectStatus, string> = {
  drafting: "bg-muted text-muted-foreground",
  planned: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300",
  approved: "bg-cyan-100 text-cyan-700 dark:bg-cyan-950 dark:text-cyan-300",
  keyframes: "bg-purple-100 text-purple-700 dark:bg-purple-950 dark:text-purple-300",
  keyframes_done: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300",
  clips: "bg-orange-100 text-orange-700 dark:bg-orange-950 dark:text-orange-300",
  clips_done: "bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300",
  stitching: "bg-yellow-100 text-yellow-700 dark:bg-yellow-950 dark:text-yellow-300",
  done: "bg-green-100 text-green-700 dark:bg-green-950 dark:text-green-300",
  failed: "bg-destructive/10 text-destructive",
};

function ProjectCard({ project }: { project: ProjectDoc }) {
  const scenes = project.scenes || [];
  const totalDur = scenes.reduce((s, sc) => s + sc.duration_seconds, 0);
  const statusColor = STATUS_COLORS[project.status];

  return (
    <Link
      href={`/projects/detail/?id=${project.id}`}
      className="block rounded-lg border p-4 hover:border-primary/50 hover:bg-secondary/30 transition-colors space-y-2"
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium line-clamp-2 flex-1">
          {project.brief.prompt || "Untitled project"}
        </p>
        <span className={cn("text-[10px] px-1.5 py-0.5 rounded-full font-medium shrink-0", statusColor)}>
          {project.status}
        </span>
      </div>
      <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
        <span>{scenes.length} scenes</span>
        <span>·</span>
        <span>{totalDur}s</span>
        <span>·</span>
        <span>{project.brief.aspect_ratio}</span>
        <span>·</span>
        <span className="capitalize">{project.mode} mode</span>
        {project.estimated_cost != null && (
          <>
            <span>·</span>
            <span>Est. ${project.estimated_cost.toFixed(2)}</span>
          </>
        )}
      </div>
      {project.created_at && (
        <p className="text-[10px] text-muted-foreground">
          {new Date(project.created_at).toLocaleDateString()}
        </p>
      )}
    </Link>
  );
}

export default function ProjectsPage() {
  const { data, isLoading } = useProjects();
  const projects = data?.items ?? [];

  return (
    <div className="container py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
          <p className="text-sm text-muted-foreground">
            Multi-scene marketing videos. Each project runs a full Plan → Keyframes → Clips → Stitch
            pipeline.
          </p>
        </div>
        <Button asChild>
          <Link href="/projects/new/">
            <Plus className="h-4 w-4 mr-2" />
            New project
          </Link>
        </Button>
      </div>

      {isLoading ? (
        <div className="flex items-center gap-2 text-sm text-muted-foreground py-8">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading projects…
        </div>
      ) : projects.length === 0 ? (
        <div className="flex flex-col items-center gap-4 py-16 text-center">
          <div className="grid place-items-center h-16 w-16 rounded-full bg-muted">
            <Film className="h-8 w-8 text-muted-foreground" />
          </div>
          <div className="space-y-1">
            <p className="font-medium">No projects yet</p>
            <p className="text-sm text-muted-foreground">
              Create your first multi-scene marketing video.
            </p>
          </div>
          <Button asChild>
            <Link href="/projects/new/">
              <Plus className="h-4 w-4 mr-2" />
              New project
            </Link>
          </Button>
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {projects.map((p) => (
            <ProjectCard key={p.id} project={p} />
          ))}
        </div>
      )}
    </div>
  );
}
