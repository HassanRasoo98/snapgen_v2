"use client";

import * as React from "react";
import { usePathname, useRouter } from "next/navigation";
import { useMe } from "@/lib/auth";

function normalizePath(p: string) {
  if (!p) return "/";
  return p.endsWith("/") ? p : `${p}/`;
}

const PUBLIC = new Set(["/login/", "/signup/"]);

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const path = normalizePath(pathname);
  const router = useRouter();
  const isPublic = PUBLIC.has(path);
  const isPendingPage = path.startsWith("/pending/");

  const { data, isLoading, isError } = useMe({ enabled: !isPublic });

  React.useEffect(() => {
    if (isPublic || isLoading) return;
    if (isError || !data) {
      router.replace("/login/");
      return;
    }
    if (data.status === "pending" && !isPendingPage) {
      router.replace("/pending/");
      return;
    }
    if (data.status === "rejected" && !isPendingPage) {
      router.replace("/login/");
      return;
    }
    if (data.status === "suspended") {
      router.replace("/login/");
      return;
    }
    if (path.startsWith("/admin/") && data.role !== "admin") {
      router.replace("/");
    }
  }, [isPublic, isLoading, isError, data, path, isPendingPage, router]);

  if (isPublic) {
    return <>{children}</>;
  }

  if (isLoading) {
    return (
      <div className="container py-24 text-center text-muted-foreground text-sm">
        Loading…
      </div>
    );
  }

  if (isError || !data) {
    return null;
  }

  if (data.status === "pending") {
    if (isPendingPage) return <>{children}</>;
    return null;
  }

  if (data.status === "rejected") {
    if (isPendingPage) return <>{children}</>;
    return null;
  }

  if (data.status !== "approved") {
    return null;
  }

  if (path.startsWith("/admin/") && data.role !== "admin") {
    return null;
  }

  return <>{children}</>;
}
