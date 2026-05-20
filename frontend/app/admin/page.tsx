"use client";

import { AdminPanel } from "@/components/admin/AdminPanel";

export default function AdminPage() {
  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Admin</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Manage users, review activity, and view platform statistics.
        </p>
      </div>
      <AdminPanel />
    </div>
  );
}
