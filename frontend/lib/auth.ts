"use client";

import type { QueryClient } from "@tanstack/react-query";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { MeUser } from "./types";

export const ME_QUERY_KEY = ["me"] as const;

export function useMe(options?: { enabled?: boolean }) {
  return useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: () => api.auth.me(),
    enabled: options?.enabled !== false,
    retry: false,
    staleTime: 60_000,
  });
}

export async function signIn(email: string, password: string): Promise<MeUser> {
  return api.auth.login({ email, password });
}

export async function signUp(
  full_name: string,
  email: string,
  password: string,
): Promise<{ id: string; status: string }> {
  return api.auth.signup({ full_name, email, password });
}

export async function signOut(queryClient: QueryClient) {
  try {
    await api.auth.logout();
  } finally {
    queryClient.removeQueries({ queryKey: ME_QUERY_KEY });
  }
}
