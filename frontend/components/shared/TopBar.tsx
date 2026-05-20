"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
  Sparkles,
  Image as ImageIcon,
  Wand2,
  History,
  Shield,
  LogOut,
  User,
  Film,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "./ThemeToggle";
import { StorageBar } from "./StorageBar";
import { useMe, signOut } from "@/lib/auth";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

function normalizePath(p: string) {
  if (!p) return "/";
  return p.endsWith("/") ? p : `${p}/`;
}

const AUTH_ONLY = new Set(["/login/", "/signup/"]);

export function TopBar() {
  const pathname = usePathname() || "/";
  const path = normalizePath(pathname);
  const router = useRouter();
  const qc = useQueryClient();
  const hideBar = AUTH_ONLY.has(path);
  const { data: me } = useMe({ enabled: !hideBar });

  const approved = me?.status === "approved";
  const isAdmin = me?.role === "admin";

  const NAV = approved
    ? [
        { href: "/", label: "Workspace", icon: Wand2 },
        { href: "/gallery/", label: "Gallery", icon: ImageIcon },
        { href: "/projects/", label: "Projects", icon: Film },
        { href: "/history/", label: "History", icon: History },
        ...(isAdmin
          ? [{ href: "/admin/", label: "Admin", icon: Shield } as const]
          : []),
      ]
    : [];

  async function logout() {
    await signOut(qc);
    router.replace("/login/");
  }

  if (hideBar) {
    return (
      <header className="sticky top-0 z-40 border-b backdrop-blur supports-[backdrop-filter]:bg-background/80 bg-background">
        <div className="container flex h-14 items-center justify-between gap-4">
          <Link href="/" className="flex items-center gap-2 font-semibold">
            <span className="grid place-items-center h-8 w-8 rounded-md bg-primary/15 text-primary">
              <Sparkles className="h-4 w-4" />
            </span>
            <span className="text-base tracking-tight">SnapGen</span>
          </Link>
          <ThemeToggle />
        </div>
      </header>
    );
  }

  return (
    <header className="sticky top-0 z-40 border-b backdrop-blur supports-[backdrop-filter]:bg-background/80 bg-background">
      <div className="container flex h-14 items-center justify-between gap-4">
        <Link href={approved ? "/" : "/login/"} className="flex items-center gap-2 font-semibold shrink-0">
          <span className="grid place-items-center h-8 w-8 rounded-md bg-primary/15 text-primary">
            <Sparkles className="h-4 w-4" />
          </span>
          <span className="text-base tracking-tight hidden sm:inline">SnapGen</span>
        </Link>

        {approved && (
          <nav className="flex items-center gap-1 overflow-x-auto">
            {NAV.map((item) => {
              const active =
                path === normalizePath(item.href) ||
                (item.href !== "/" && path.startsWith(normalizePath(item.href)));
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-md transition-colors shrink-0",
                    active
                      ? "bg-secondary text-foreground"
                      : "text-muted-foreground hover:text-foreground hover:bg-secondary/60",
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
        )}

        <div className="flex items-center gap-2 shrink-0">
          {approved && <StorageBar />}
          <ThemeToggle />
          {me && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" className="h-9 w-9" aria-label="Account">
                  <User className="h-4 w-4" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel className="font-normal">
                  <div className="text-sm font-medium">{me.full_name}</div>
                  <div className="text-xs text-muted-foreground truncate">{me.email}</div>
                  <div className="text-[10px] text-muted-foreground mt-1 capitalize">
                    {me.role} · {me.status}
                  </div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => logout()}>
                  <LogOut className="mr-2 h-4 w-4" />
                  Log out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </div>
    </header>
  );
}
