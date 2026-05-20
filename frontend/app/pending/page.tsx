"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { signOut, useMe } from "@/lib/auth";

export default function PendingPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { data, isLoading, refetch } = useMe();

  React.useEffect(() => {
    if (isLoading) return;
    if (!data) {
      router.replace("/login/");
      return;
    }
    if (data.status === "approved") {
      router.replace("/");
    }
  }, [data, isLoading, router]);

  async function logout() {
    await signOut(qc);
    router.replace("/login/");
  }

  if (isLoading || !data) {
    return (
      <div className="container max-w-lg py-24 text-center text-muted-foreground text-sm">
        Loading…
      </div>
    );
  }

  if (data.status === "rejected") {
    return (
      <div className="container max-w-lg py-16 space-y-4 text-center">
        <h1 className="text-xl font-semibold">Account rejected</h1>
        <p className="text-sm text-muted-foreground">
          Your signup request was not approved. Contact your administrator if you believe this is a mistake.
        </p>
        <Button variant="outline" onClick={logout}>
          Sign out
        </Button>
      </div>
    );
  }

  return (
    <div className="container max-w-lg py-16 space-y-6 text-center">
      <h1 className="text-xl font-semibold">Awaiting approval</h1>
      <p className="text-sm text-muted-foreground">
        Hi {data.full_name}, your account is pending admin review. You will be able to use SnapGen
        once an administrator approves your request.
      </p>
      <div className="flex flex-wrap gap-2 justify-center">
        <Button variant="secondary" onClick={() => refetch()}>
          Check status
        </Button>
        <Button variant="outline" onClick={logout}>
          Sign out
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        <Link href="/login/" className="hover:underline">
          Back to sign in
        </Link>
      </p>
    </div>
  );
}
