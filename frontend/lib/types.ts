export type AssetKind = "image" | "video";
export type AssetSource = "generated" | "uploaded";

export interface Asset {
  id: string;
  kind: AssetKind;
  source: AssetSource;
  filename: string;
  mime_type: string;
  size_bytes: number;
  prompt: string | null;
  model: string | null;
  created_at: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost: number | null;
  currency: string | null;
  pricing_version: string | null;
  url: string;
  download_url: string;
}

export interface StorageStats {
  used_bytes: number;
  total_bytes: number;
  percent: number;
  soft_warned: boolean;
  hard_warned: boolean;
}

export type JobStatus = "pending" | "running" | "done" | "failed";

export interface JobState {
  id: string;
  user_id?: string;
  kind: AssetKind;
  status: JobStatus;
  asset_id: string | null;
  error: string | null;
  prompt?: string | null;
  model?: string | null;
  settings?: Record<string, unknown> | null;
  evaluation?: Record<string, unknown> | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost: number | null;
  currency: string | null;
  pricing_version: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export type AccountStatus = "pending" | "approved" | "rejected" | "suspended";

export interface MeUser {
  id: string;
  full_name: string;
  email: string;
  role: "user" | "admin";
  status: AccountStatus;
  storage_quota_bytes: number | null;
}

export interface HistoryJobRow {
  id: string;
  kind: AssetKind;
  status: JobStatus;
  asset_id: string | null;
  error: string | null;
  prompt: string | null;
  model: string | null;
  settings: Record<string, unknown>;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost: number | null;
  currency: string | null;
  pricing_version: string | null;
  started_at: string | null;
  finished_at: string | null;
  evaluation?: Record<string, unknown> | null;
  asset: {
    id: string;
    kind: AssetKind;
    mime_type: string;
    size_bytes: number;
    url: string;
    download_url: string;
  } | null;
}

export interface AdminUserRow {
  id: string;
  email: string;
  full_name: string;
  role: string;
  status: AccountStatus;
  storage_quota_bytes: number | null;
  created_at: string | null;
  approved_at: string | null;
  last_login_at: string | null;
}

export interface AdminStatsOverview {
  users_total: number;
  users_by_status: Record<string, number>;
  storage_used_bytes_disk: number;
  storage_allocated_bytes_users: number;
  storage_global_limit_bytes: number;
  jobs_total: number;
  jobs_by_kind: Record<string, number>;
  estimated_cost_total: number;
  estimated_cost_24h: number;
  estimated_cost_7d: number;
  estimated_cost_30d: number;
  currency: string;
}

export interface AdminUserStatsRow {
  id: string;
  email: string;
  full_name: string;
  status: AccountStatus;
  used_bytes: number;
  effective_quota_bytes: number;
  generations_count: number;
  estimated_cost_total: number;
}

export interface AdminGenerationAssetSummary {
  id: string;
  kind: AssetKind;
  mime_type: string;
  size_bytes: number;
  url: string;
  download_url: string;
}

export interface AdminGenerationDetail {
  id: string;
  user_id: string | null;
  user_email: string | null;
  user_full_name: string | null;
  kind: AssetKind;
  status: JobStatus;
  prompt: string | null;
  model: string | null;
  settings: Record<string, unknown>;
  evaluation: Record<string, unknown> | null;
  error: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost: number | null;
  currency: string | null;
  pricing_version: string | null;
  started_at: string | null;
  finished_at: string | null;
  output_asset: AdminGenerationAssetSummary | null;
  source_image_asset: AdminGenerationAssetSummary | null;
}

export type ImageAspectRatio = "16:9" | "9:16" | "1:1" | "4:3" | "3:4";
export type VideoAspectRatio = "16:9" | "9:16";
export type VeoVideoDuration = 4 | 6 | 8;
export type RunpodWanVideoDuration = 5 | 10 | 15;
export type VideoDuration = VeoVideoDuration | RunpodWanVideoDuration;
export type VideoMode = "text" | "image";
export type VideoProvider = "veo" | "runpod_wan_i2v";
export type RunpodWanVideoSize = "720p" | "1080p";

// ─── Projects ─────────────────────────────────────────────────────────────────

export type ProjectStatus =
  | "drafting"
  | "planned"
  | "approved"
  | "keyframes"
  | "keyframes_done"
  | "clips"
  | "clips_done"
  | "stitching"
  | "done"
  | "failed";

export type SceneStatus =
  | "pending"
  | "keyframe_running"
  | "keyframe_done"
  | "clip_running"
  | "ready"
  | "failed"
  | "skipped";

export interface SceneDoc {
  seq: number;
  role: "intro" | "content" | "outro";
  provider: VideoProvider;
  duration_seconds: number;
  visual_brief: string;
  motion_brief: string;
  on_screen_text: string | null;
  source_image_hint: string;
  keyframe_asset_id: string | null;
  keyframe_url?: string | null;
  clip_job_id: string | null;
  clip_asset_id: string | null;
  clip_url?: string | null;
  status: SceneStatus;
  keyframe_attempts: number;
  clip_attempts: number;
  error: string | null;
  user_locked: boolean;
}

export interface ProjectBrief {
  prompt: string;
  target_duration_seconds: number;
  aspect_ratio: VideoAspectRatio;
  preferred_provider: VideoProvider;
  style_anchor: string;
  infographic_asset_id: string | null;
  reference_asset_ids: string[];
}

export interface ProjectDoc {
  id: string;
  user_id: string;
  status: ProjectStatus;
  mode: "auto" | "manual";
  brief: ProjectBrief;
  extracted: Record<string, unknown> | null;
  scenes: SceneDoc[];
  final_asset_id: string | null;
  final_url: string | null;
  estimated_cost: number | null;
  actual_cost: number | null;
  currency: string;
  pricing_version: string;
  created_at: string | null;
  approved_at: string | null;
  finished_at: string | null;
}

export interface AdminProjectRow {
  id: string;
  user_id: string | null;
  status: ProjectStatus;
  mode: "auto" | "manual";
  prompt: string;
  target_duration_seconds: number | null;
  aspect_ratio: string | null;
  scene_count: number;
  estimated_cost: number | null;
  actual_cost: number | null;
  currency: string;
  created_at: string | null;
  approved_at: string | null;
  finished_at: string | null;
}
