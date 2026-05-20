import type {
  AdminGenerationDetail,
  AdminProjectRow,
  AdminStatsOverview,
  AdminUserRow,
  AdminUserStatsRow,
  Asset,
  HistoryJobRow,
  ImageAspectRatio,
  JobState,
  MeUser,
  ProjectDoc,
  StorageStats,
  VideoAspectRatio,
  VideoDuration,
  VideoMode,
  VideoProvider,
  RunpodWanVideoSize,
  SceneDoc,
} from "./types";

const API_BASE = "/api";

class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

function shouldRedirectOn401(path: string): boolean {
  if (typeof window === "undefined") return false;
  const p = path.split("?")[0];
  if (
    p.startsWith("/auth/login") ||
    p.startsWith("/auth/signup") ||
    p.startsWith("/auth/me")
  ) {
    return false;
  }
  return true;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: "include",
    ...init,
    headers: {
      ...(init.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(init.headers ?? {}),
    },
  });
  if (res.status === 401 && shouldRedirectOn401(path)) {
    window.location.assign("/login/");
  }
  if (!res.ok) {
    let detail: unknown = null;
    let message = `HTTP ${res.status}`;
    try {
      detail = await res.json();
      const d = detail as { detail?: unknown };
      if (d?.detail) {
        if (typeof d.detail === "string") message = d.detail;
        else if (typeof d.detail === "object" && d.detail !== null) {
          const m = (d.detail as { message?: string }).message;
          if (m) message = m;
        }
      }
    } catch {
      // ignore
    }
    throw new ApiError(res.status, detail, message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export { ApiError };

export const api = {
  auth: {
    me: () => request<MeUser>("/auth/me"),
    signup: (body: { full_name: string; email: string; password: string }) =>
      request<{ id: string; status: string }>("/auth/signup", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    login: (body: { email: string; password: string }) =>
      request<MeUser>("/auth/login", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    logout: () =>
      request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  },
  history: {
    jobs: (params: {
      kind?: string;
      status?: string;
      from?: string;
      to?: string;
      offset?: number;
      limit?: number;
    } = {}) => {
      const q = new URLSearchParams();
      if (params.kind) q.set("kind", params.kind);
      if (params.status) q.set("status", params.status);
      if (params.from) q.set("from", params.from);
      if (params.to) q.set("to", params.to);
      if (params.offset != null) q.set("offset", String(params.offset));
      if (params.limit != null) q.set("limit", String(params.limit));
      const qs = q.toString();
      return request<{ items: HistoryJobRow[]; offset: number; limit: number }>(
        `/history/jobs${qs ? "?" + qs : ""}`,
      );
    },
    job: (id: string) => request<HistoryJobRow>(`/history/jobs/${id}`),
    activity: (offset = 0, limit = 100) =>
      request<{ items: Record<string, unknown>[] }>(
        `/history/activity?offset=${offset}&limit=${limit}`,
      ),
  },
  admin: {
    users: (params: { status?: string; q?: string } = {}) => {
      const q = new URLSearchParams();
      if (params.status) q.set("status", params.status);
      if (params.q) q.set("q", params.q);
      const qs = q.toString();
      return request<{ items: AdminUserRow[] }>(`/admin/users${qs ? "?" + qs : ""}`);
    },
    user: (id: string) => request<Record<string, unknown>>(`/admin/users/${id}`),
    approve: (id: string) =>
      request<{ id: string; status: string }>(`/admin/users/${id}/approve`, {
        method: "POST",
      }),
    reject: (id: string) =>
      request<{ id: string; status: string }>(`/admin/users/${id}/reject`, {
        method: "POST",
      }),
    suspend: (id: string) =>
      request<{ id: string; status: string }>(`/admin/users/${id}/suspend`, {
        method: "POST",
      }),
    reinstate: (id: string) =>
      request<{ id: string; status: string }>(`/admin/users/${id}/reinstate`, {
        method: "POST",
      }),
    patchUser: (id: string, body: { role?: string; storage_quota_bytes?: number }) =>
      request<Record<string, unknown>>(`/admin/users/${id}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }),
    deleteUser: (id: string) =>
      request<void>(`/admin/users/${id}`, { method: "DELETE" }),
    jobs: (params: Record<string, string | number | undefined> = {}) => {
      const q = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== "") q.set(k, String(v));
      });
      const qs = q.toString();
      return request<{ items: Record<string, unknown>[] }>(
        `/admin/jobs${qs ? "?" + qs : ""}`,
      );
    },
    assets: (params: Record<string, string | undefined> = {}) => {
      const q = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v) q.set(k, v);
      });
      const qs = q.toString();
      return request<{ items: Record<string, unknown>[] }>(
        `/admin/assets${qs ? "?" + qs : ""}`,
      );
    },
    activity: (params: Record<string, string | number | undefined> = {}) => {
      const q = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== "") q.set(k, String(v));
      });
      const qs = q.toString();
      return request<{ items: Record<string, unknown>[] }>(
        `/admin/activity${qs ? "?" + qs : ""}`,
      );
    },
    statsOverview: () => request<AdminStatsOverview>("/admin/stats/overview"),
    statsUsers: () => request<{ items: AdminUserStatsRow[] }>("/admin/stats/users"),
    generationDetail: (jobId: string) =>
      request<AdminGenerationDetail>(`/admin/generations/${jobId}`),
    projects: (params: { user_id?: string; status?: string; offset?: number; limit?: number } = {}) => {
      const q = new URLSearchParams();
      if (params.user_id) q.set("user_id", params.user_id);
      if (params.status) q.set("status", params.status);
      if (params.offset != null) q.set("offset", String(params.offset));
      if (params.limit != null) q.set("limit", String(params.limit));
      const qs = q.toString();
      return request<{ items: AdminProjectRow[]; offset: number; limit: number }>(
        `/admin/projects${qs ? "?" + qs : ""}`,
      );
    },
    project: (id: string) => request<ProjectDoc>(`/admin/projects/${id}`),
  },
  storage: {
    get: () => request<StorageStats>("/storage"),
  },
  assets: {
    list: (params: { type?: string; source?: string } = {}) => {
      const q = new URLSearchParams();
      if (params.type) q.set("type", params.type);
      if (params.source) q.set("source", params.source);
      const qs = q.toString();
      return request<{ items: Asset[] }>(`/assets${qs ? "?" + qs : ""}`);
    },
    delete: (id: string) =>
      request<void>(`/assets/${id}`, { method: "DELETE" }),
    upload: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return request<Asset>("/upload", { method: "POST", body: fd });
    },
  },
  jobs: {
    get: (id: string) => request<JobState>(`/jobs/${id}`),
  },
  projects: {
    create: (body: {
      prompt: string;
      target_duration_seconds: number;
      aspect_ratio: VideoAspectRatio;
      mode: "auto" | "manual";
      preferred_provider: VideoProvider;
      infographic_asset_id?: string | null;
      reference_asset_ids?: string[];
    }) =>
      request<ProjectDoc>("/projects", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    list: (params: { status?: string; offset?: number; limit?: number } = {}) => {
      const q = new URLSearchParams();
      if (params.status) q.set("status", params.status);
      if (params.offset != null) q.set("offset", String(params.offset));
      if (params.limit != null) q.set("limit", String(params.limit));
      const qs = q.toString();
      return request<{ items: ProjectDoc[]; offset: number; limit: number }>(
        `/projects${qs ? "?" + qs : ""}`,
      );
    },
    get: (id: string) => request<ProjectDoc>(`/projects/${id}`),
    approve: (id: string) =>
      request<ProjectDoc>(`/projects/${id}/approve`, { method: "POST" }),
    approveKeyframes: (id: string) =>
      request<ProjectDoc>(`/projects/${id}/approve-keyframes`, { method: "POST" }),
    patchScene: (
      projectId: string,
      seq: number,
      body: {
        visual_brief?: string;
        motion_brief?: string;
        on_screen_text?: string;
        duration_seconds?: number;
        provider?: VideoProvider;
        source_image_hint?: string;
      },
    ) =>
      request<ProjectDoc>(`/projects/${projectId}/scenes/${seq}`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    regenScene: (projectId: string, seq: number, stage: "keyframe" | "clip") =>
      request<ProjectDoc>(
        `/projects/${projectId}/scenes/${seq}/regenerate?stage=${stage}`,
        { method: "POST" },
      ),
    stitch: (projectId: string) =>
      request<ProjectDoc>(`/projects/${projectId}/stitch`, { method: "POST" }),
    skipScene: (projectId: string, seq: number) =>
      request<ProjectDoc>(`/projects/${projectId}/scenes/${seq}/skip`, { method: "POST" }),
    delete: (id: string) =>
      request<void>(`/projects/${id}`, { method: "DELETE" }),
  },
  generate: {
    image: (body: { prompt: string; aspect_ratio: ImageAspectRatio }) =>
      request<{ job_id: string; status: string; kind: string }>(
        "/generate/image",
        { method: "POST", body: JSON.stringify(body) },
      ),
    refineVideoPrompt: (body: {
      prompt: string;
      duration: VideoDuration;
      mode: VideoMode;
      aspect_ratio: VideoAspectRatio;
      video_provider: VideoProvider;
      has_audio_url?: boolean;
      image_asset_id?: string;
      runpod_video_size?: RunpodWanVideoSize;
    }) =>
      request<{
        refined_prompt: string;
        issues: string[];
        score: number;
        min_score: number;
        passed: boolean;
        voiceover_note?: string | null;
        suggested_negative_prompt?: string | null;
      }>("/generate/video/refine-prompt", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    video: (body: {
      prompt: string;
      duration: VideoDuration;
      mode: VideoMode;
      image_asset_id?: string;
      aspect_ratio: VideoAspectRatio;
      video_provider?: VideoProvider;
      negative_prompt?: string;
      audio?: string;
      runpod_video_size?: RunpodWanVideoSize;
    }) =>
      request<{ job_id: string; status: string; kind: string }>(
        "/generate/video",
        { method: "POST", body: JSON.stringify(body) },
      ),
  },
};
