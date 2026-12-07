import { cache } from "react";
import { redirect } from "next/navigation";

import { fetchMe, type MeResponse } from "@/lib/api";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export const getServerAuth = cache(async () => {
  const supabase = await createSupabaseServerClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return { user: null, accessToken: null };
  }

  const {
    data: { session },
  } = await supabase.auth.getSession();

  return { user, accessToken: session?.access_token ?? null };
});

export async function requireAuth() {
  const auth = await getServerAuth();
  if (!auth.user) {
    redirect("/login");
  }
  return auth;
}

export const getMe = cache(async (accessToken: string): Promise<MeResponse> => {
  return fetchMe(accessToken);
});
