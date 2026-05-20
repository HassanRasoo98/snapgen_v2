"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type {
  AdminGenerationDetail,
  AdminProjectRow,
  AdminStatsOverview,
  AdminUserRow,
  AdminUserStatsRow,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatBytes } from "@/lib/utils";

function fmtCost(n: number, cur: string) {
  return `${n.toFixed(2)} ${cur}`;
}

function GenerationDetailBody({ data }: { data: AdminGenerationDetail }) {
  const ev = data.evaluation;
  const issues = ev && Array.isArray(ev.issues) ? (ev.issues as string[]) : [];

  return (
    <div className="space-y-4 text-sm">
      <div className="grid gap-2 sm:grid-cols-2 text-xs">
        <div>
          <span className="text-muted-foreground">Job ID</span>
          <div className="font-mono break-all">{data.id}</div>
        </div>
        <div>
          <span className="text-muted-foreground">User</span>
          <div>
            {data.user_full_name ?? "—"}{" "}
            <span className="text-muted-foreground">({data.user_email ?? data.user_id ?? "—"})</span>
          </div>
        </div>
        <div>
          <span className="text-muted-foreground">Kind / status</span>
          <div>
            {data.kind} · {data.status}
          </div>
        </div>
        <div>
          <span className="text-muted-foreground">Model</span>
          <div className="font-mono text-xs break-all">{data.model ?? "—"}</div>
        </div>
      </div>

      <div>
        <div className="text-xs font-medium text-muted-foreground mb-1">Prompt</div>
        <p className="whitespace-pre-wrap rounded-md border bg-muted/30 p-3 text-sm">
          {data.prompt ?? "—"}
        </p>
      </div>

      {data.error && (
        <div>
          <div className="text-xs font-medium text-destructive mb-1">Error</div>
          <p className="whitespace-pre-wrap rounded-md border border-destructive/30 bg-destructive/5 p-3">
            {data.error}
          </p>
        </div>
      )}

      <div>
        <div className="text-xs font-medium text-muted-foreground mb-1">Evaluation</div>
        {!ev || (typeof ev === "object" && Object.keys(ev).length === 0) ? (
          <p className="text-muted-foreground">No evaluation stored.</p>
        ) : (
          <div className="rounded-md border p-3 space-y-2 bg-muted/20">
            {"skipped" in ev && ev.skipped ? (
              <p className="text-xs text-muted-foreground">
                Skipped: {String(ev.reason ?? "")}
              </p>
            ) : (
              <>
                {"score" in ev && (
                  <p>
                    <span className="text-muted-foreground">Score</span>{" "}
                    <span className="font-semibold">{String(ev.score)}</span>
                    {"min_score" in ev && ev.min_score != null && (
                      <span className="text-muted-foreground">
                        {" "}
                        (min {String(ev.min_score)})
                      </span>
                    )}
                    {"passed" in ev && (
                      <span className="ml-2">
                        {ev.passed ? "· passed" : "· did not pass threshold"}
                      </span>
                    )}
                  </p>
                )}
                {issues.length > 0 && (
                  <ul className="list-disc pl-4 text-xs space-y-0.5">
                    {issues.map((x, i) => (
                      <li key={i}>{x}</li>
                    ))}
                  </ul>
                )}
                {"refined_prompt" in ev && typeof ev.refined_prompt === "string" && (
                  <div>
                    <div className="text-xs text-muted-foreground mb-1">Refined prompt</div>
                    <p className="whitespace-pre-wrap text-xs rounded bg-background p-2 border">
                      {ev.refined_prompt}
                    </p>
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>

      {data.source_image_asset && (
        <div>
          <div className="text-xs font-medium text-muted-foreground mb-1">Source image</div>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={data.source_image_asset.url}
            alt="Source"
            className="max-h-64 rounded-md border object-contain bg-black/5"
          />
        </div>
      )}

      {data.output_asset && (
        <div>
          <div className="text-xs font-medium text-muted-foreground mb-1">Output</div>
          {data.output_asset.kind === "video" ? (
            <video
              src={data.output_asset.url}
              controls
              className="w-full max-h-72 rounded-md border bg-black"
            />
          ) : (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={data.output_asset.url}
              alt="Output"
              className="max-h-96 rounded-md border object-contain bg-black/5"
            />
          )}
        </div>
      )}

      <div className="text-xs text-muted-foreground flex flex-wrap gap-x-4 gap-y-1">
        {data.started_at && <span>Started {new Date(data.started_at).toLocaleString()}</span>}
        {data.finished_at && <span>Finished {new Date(data.finished_at).toLocaleString()}</span>}
        {data.estimated_cost != null && data.currency && (
          <span>Est. cost {Number(data.estimated_cost).toFixed(4)} {data.currency}</span>
        )}
      </div>
    </div>
  );
}

export function AdminPanel() {
  const qc = useQueryClient();
  const [tab, setTab] = React.useState("users");
  const [userFilter, setUserFilter] = React.useState("all");
  const [q, setQ] = React.useState("");

  const usersQ = useQuery({
    queryKey: ["admin", "users", userFilter, q],
    queryFn: () =>
      api.admin.users({
        status: userFilter === "all" ? undefined : userFilter,
        q: q || undefined,
      }),
  });

  const statsQ = useQuery({
    queryKey: ["admin", "stats", "overview"],
    queryFn: () => api.admin.statsOverview(),
  });

  const userStatsQ = useQuery({
    queryKey: ["admin", "stats", "users"],
    queryFn: () => api.admin.statsUsers(),
    enabled: tab === "stats",
  });

  const jobsQ = useQuery({
    queryKey: ["admin", "jobs"],
    queryFn: () => api.admin.jobs({ limit: 100 }),
    enabled: tab === "jobs",
  });

  const adminProjectsQ = useQuery({
    queryKey: ["admin", "projects"],
    queryFn: () => api.admin.projects({ limit: 100 }),
    enabled: tab === "projects",
  });

  const activityQ = useQuery({
    queryKey: ["admin", "activity"],
    queryFn: () => api.admin.activity({ limit: 150 }),
    enabled: tab === "activity",
  });

  const invalidateUsers = () => {
    qc.invalidateQueries({ queryKey: ["admin", "users"] });
    qc.invalidateQueries({ queryKey: ["admin", "stats"] });
  };

  const approve = useMutation({
    mutationFn: (id: string) => api.admin.approve(id),
    onSuccess: () => {
      toast.success("User approved");
      invalidateUsers();
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });
  const reject = useMutation({
    mutationFn: (id: string) => api.admin.reject(id),
    onSuccess: () => {
      toast.success("User rejected");
      invalidateUsers();
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });
  const suspend = useMutation({
    mutationFn: (id: string) => api.admin.suspend(id),
    onSuccess: () => {
      toast.success("User suspended");
      invalidateUsers();
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });
  const reinstate = useMutation({
    mutationFn: (id: string) => api.admin.reinstate(id),
    onSuccess: () => {
      toast.success("User reinstated");
      invalidateUsers();
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });
  const delUser = useMutation({
    mutationFn: (id: string) => api.admin.deleteUser(id),
    onSuccess: () => {
      toast.success("User deleted");
      invalidateUsers();
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });

  const [quotaUser, setQuotaUser] = React.useState<AdminUserRow | null>(null);
  const [quotaBytes, setQuotaBytes] = React.useState("");
  const patchQuota = useMutation({
    mutationFn: async () => {
      if (!quotaUser) return;
      const n = parseInt(quotaBytes, 10);
      if (!Number.isFinite(n) || n < 1) throw new Error("Invalid bytes");
      await api.admin.patchUser(quotaUser.id, { storage_quota_bytes: n });
    },
    onSuccess: () => {
      toast.success("Quota updated");
      setQuotaUser(null);
      invalidateUsers();
    },
    onError: (e) =>
      toast.error(e instanceof Error ? e.message : "Failed to update quota"),
  });

  const [deleteId, setDeleteId] = React.useState<string | null>(null);
  const [genJobId, setGenJobId] = React.useState<string | null>(null);

  const genDetailQ = useQuery({
    queryKey: ["admin", "generation", genJobId],
    queryFn: () => api.admin.generationDetail(genJobId!),
    enabled: !!genJobId,
  });

  const overview = statsQ.data as AdminStatsOverview | undefined;

  return (
    <div className="space-y-6">
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="flex-wrap h-auto gap-1">
          <TabsTrigger value="users">Users</TabsTrigger>
          <TabsTrigger value="jobs">Generations</TabsTrigger>
          <TabsTrigger value="projects">Projects</TabsTrigger>
          <TabsTrigger value="activity">Activity</TabsTrigger>
          <TabsTrigger value="stats">Stats</TabsTrigger>
        </TabsList>

        <TabsContent value="users" className="space-y-4">
          <div className="flex flex-wrap gap-2 items-end">
            <div className="space-y-1">
              <Label className="text-xs">Status</Label>
              <select
                className="flex h-9 rounded-md border border-input bg-background px-2 text-sm"
                value={userFilter}
                onChange={(e) => setUserFilter(e.target.value)}
              >
                <option value="all">All</option>
                <option value="pending">Pending</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
                <option value="suspended">Suspended</option>
              </select>
            </div>
            <div className="space-y-1 flex-1 min-w-[160px]">
              <Label className="text-xs">Search</Label>
              <Input
                placeholder="Email or name"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>
            <Button variant="secondary" size="sm" onClick={() => usersQ.refetch()}>
              Refresh
            </Button>
          </div>
          <div className="rounded-md border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Email</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(usersQ.data?.items ?? []).map((u) => (
                  <TableRow key={u.id}>
                    <TableCell className="font-mono text-xs">{u.email}</TableCell>
                    <TableCell>{u.full_name}</TableCell>
                    <TableCell>{u.role}</TableCell>
                    <TableCell>{u.status}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex flex-wrap justify-end gap-1">
                      {u.status === "pending" && (
                        <>
                          <Button
                            size="sm"
                            variant="default"
                            disabled={approve.isPending}
                            onClick={() => approve.mutate(u.id)}
                          >
                            Approve
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={reject.isPending}
                            onClick={() => reject.mutate(u.id)}
                          >
                            Reject
                          </Button>
                        </>
                      )}
                      {u.status === "approved" && (
                        <Button
                          size="sm"
                          variant="destructive"
                          disabled={suspend.isPending}
                          onClick={() => suspend.mutate(u.id)}
                        >
                          Suspend
                        </Button>
                      )}
                      {u.status === "suspended" && (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={reinstate.isPending}
                          onClick={() => reinstate.mutate(u.id)}
                        >
                          Reinstate
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setQuotaUser(u);
                          setQuotaBytes(
                            u.storage_quota_bytes != null
                              ? String(u.storage_quota_bytes)
                              : String(5 * 1024 * 1024 * 1024),
                          );
                        }}
                      >
                        Quota
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => setDeleteId(u.id)}>
                        Delete
                      </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="jobs">
          <div className="rounded-md border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Started</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Prompt</TableHead>
                  <TableHead>Cost</TableHead>
                  <TableHead className="w-[100px]"> </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(jobsQ.data?.items ?? []).map((j) => (
                  <TableRow key={String(j.id)}>
                    <TableCell className="text-xs whitespace-nowrap">
                      {j.started_at
                        ? new Date(String(j.started_at)).toLocaleString()
                        : "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[11px] max-w-[120px] truncate">
                      {String(j.user_id ?? "—")}
                    </TableCell>
                    <TableCell>{String(j.kind)}</TableCell>
                    <TableCell>{String(j.status)}</TableCell>
                    <TableCell className="max-w-[200px] truncate text-muted-foreground">
                      {String(j.prompt ?? "—")}
                    </TableCell>
                    <TableCell className="text-xs">
                      {j.estimated_cost != null
                        ? `${Number(j.estimated_cost).toFixed(4)} ${String(j.currency ?? "")}`
                        : "—"}
                    </TableCell>
                    <TableCell>
                      <Button size="sm" variant="outline" onClick={() => setGenJobId(String(j.id))}>
                        Details
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="projects">
          <div className="rounded-md border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Created</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Mode</TableHead>
                  <TableHead>Prompt</TableHead>
                  <TableHead>Scenes</TableHead>
                  <TableHead>Duration</TableHead>
                  <TableHead>Est. cost</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(adminProjectsQ.data?.items ?? []).map((p) => (
                  <TableRow key={p.id}>
                    <TableCell className="text-xs whitespace-nowrap">
                      {p.created_at ? new Date(p.created_at).toLocaleString() : "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[11px] max-w-[100px] truncate">
                      {p.user_id ?? "—"}
                    </TableCell>
                    <TableCell className="text-xs">{p.status}</TableCell>
                    <TableCell className="text-xs capitalize">{p.mode}</TableCell>
                    <TableCell className="max-w-[200px] truncate text-xs text-muted-foreground">
                      {p.prompt || "—"}
                    </TableCell>
                    <TableCell className="text-xs">{p.scene_count}</TableCell>
                    <TableCell className="text-xs">
                      {p.target_duration_seconds != null ? `${p.target_duration_seconds}s` : "—"}
                    </TableCell>
                    <TableCell className="text-xs">
                      {p.estimated_cost != null
                        ? `${p.estimated_cost.toFixed(2)} ${p.currency}`
                        : "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="activity">
          <div className="rounded-md border overflow-x-auto max-h-[480px] overflow-y-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Target</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(activityQ.data?.items ?? []).map((a) => (
                  <TableRow key={String(a.id)}>
                    <TableCell className="text-xs whitespace-nowrap">
                      {a.created_at
                        ? new Date(String(a.created_at)).toLocaleString()
                        : "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[11px] max-w-[100px] truncate">
                      {String(a.user_id ?? "—")}
                    </TableCell>
                    <TableCell>{String(a.action)}</TableCell>
                    <TableCell className="text-xs">
                      {String(a.target_kind ?? "")} {String(a.target_id ?? "")}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="stats" className="space-y-4">
          {overview && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Users</CardTitle>
                </CardHeader>
                <CardContent className="text-2xl font-semibold">
                  {overview.users_total}
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Disk used</CardTitle>
                </CardHeader>
                <CardContent className="text-lg font-semibold">
                  {formatBytes(overview.storage_used_bytes_disk)} /{" "}
                  {formatBytes(overview.storage_global_limit_bytes)}
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Jobs</CardTitle>
                </CardHeader>
                <CardContent className="text-sm">
                  Total {overview.jobs_total} · image{" "}
                  {(overview.jobs_by_kind && overview.jobs_by_kind.image) ?? 0} · video{" "}
                  {(overview.jobs_by_kind && overview.jobs_by_kind.video) ?? 0}
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Est. cost (24h)</CardTitle>
                </CardHeader>
                <CardContent className="text-lg font-semibold">
                  {fmtCost(overview.estimated_cost_24h, overview.currency)}
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Est. cost (7d)</CardTitle>
                </CardHeader>
                <CardContent className="text-lg font-semibold">
                  {fmtCost(overview.estimated_cost_7d, overview.currency)}
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Est. cost (all)</CardTitle>
                </CardHeader>
                <CardContent className="text-lg font-semibold">
                  {fmtCost(overview.estimated_cost_total, overview.currency)}
                </CardContent>
              </Card>
            </div>
          )}
          <div className="rounded-md border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>User</TableHead>
                  <TableHead>Storage</TableHead>
                  <TableHead>Gens</TableHead>
                  <TableHead>Cost</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(userStatsQ.data?.items ?? ([] as AdminUserStatsRow[])).map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>
                      <div className="font-medium text-sm">{r.full_name}</div>
                      <div className="text-[11px] text-muted-foreground font-mono">{r.email}</div>
                    </TableCell>
                    <TableCell className="text-xs">
                      {formatBytes(r.used_bytes)} / {formatBytes(r.effective_quota_bytes)}
                    </TableCell>
                    <TableCell>{r.generations_count}</TableCell>
                    <TableCell className="text-xs">
                      {r.estimated_cost_total.toFixed(2)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>
      </Tabs>

      <Dialog open={!!genJobId} onOpenChange={(o) => !o && setGenJobId(null)}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Generation request</DialogTitle>
          </DialogHeader>
          {genDetailQ.isLoading && (
            <p className="text-sm text-muted-foreground">Loading…</p>
          )}
          {genDetailQ.isError && (
            <p className="text-sm text-destructive">
              {genDetailQ.error instanceof ApiError
                ? genDetailQ.error.message
                : "Failed to load"}
            </p>
          )}
          {genDetailQ.data && (
            <GenerationDetailBody data={genDetailQ.data} />
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setGenJobId(null)}>
              Close
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!quotaUser} onOpenChange={(o) => !o && setQuotaUser(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Storage quota (bytes)</DialogTitle>
          </DialogHeader>
          <p className="text-xs text-muted-foreground">
            User: {quotaUser?.email}. Example: 5368709120 = 5 GiB.
          </p>
          <Input
            value={quotaBytes}
            onChange={(e) => setQuotaBytes(e.target.value)}
            inputMode="numeric"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setQuotaUser(null)}>
              Cancel
            </Button>
            <Button disabled={patchQuota.isPending} onClick={() => patchQuota.mutate()}>
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!deleteId} onOpenChange={(o) => !o && setDeleteId(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete user?</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            This removes the user, all their assets, jobs, and sessions. This cannot be undone.
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteId(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={delUser.isPending}
              onClick={() => {
                if (!deleteId) return;
                delUser.mutate(deleteId, {
                  onSettled: () => setDeleteId(null),
                });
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
