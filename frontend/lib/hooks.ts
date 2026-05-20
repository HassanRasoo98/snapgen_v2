"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { ProjectStatus } from "./types";
export { useMe, signOut } from "./auth";

const PROJECT_TERMINAL_STATUSES: ProjectStatus[] = ["done", "failed"];

export function useStorage() {
  return useQuery({
    queryKey: ["storage"],
    queryFn: () => api.storage.get(),
    refetchInterval: 5000,
  });
}

export function useAssets(filters: { type?: string; source?: string } = {}) {
  return useQuery({
    queryKey: ["assets", filters],
    queryFn: () => api.assets.list(filters),
  });
}

export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.jobs.get(jobId as string),
    enabled: !!jobId,
    refetchInterval: (q) => {
      const data = q.state.data;
      if (!data) return 2000;
      if (data.status === "done" || data.status === "failed") return false;
      return 2000;
    },
  });
}

export function useProject(projectId: string | null) {
  return useQuery({
    queryKey: ["project", projectId],
    queryFn: () => api.projects.get(projectId as string),
    enabled: !!projectId,
    refetchInterval: (q) => {
      const data = q.state.data;
      if (!data) return 3000;
      if (PROJECT_TERMINAL_STATUSES.includes(data.status)) return false;
      return 3000;
    },
  });
}

export function useProjects(params: { status?: string } = {}) {
  return useQuery({
    queryKey: ["projects", params],
    queryFn: () => api.projects.list(params),
  });
}
