import { connection } from "next/server";

import { requireAuth } from "@/lib/auth";

export const instant = false;

export default async function AuthenticatedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // Authenticated pages depend on per-request cookies and token state. Defer to
  // request time so Cache Components never prerender a shell that reads the
  // clock (for example inside the Supabase session client).
  await connection();
  await requireAuth();
  return children;
}
