import { redirect } from "next/navigation";

import { HotelManager } from "@/components/app/hotel-manager";
import { listHotels } from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";

export const metadata = { title: "Hotels" };
export const instant = false;

export default async function HotelsPage() {
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  const me = await getMe(accessToken);
  const organization = me.organizations[0];
  if (!organization) {
    redirect("/onboarding");
  }

  const hotels = await listHotels(accessToken, organization.id);
  const canManage =
    organization.role === "owner" ||
    organization.role === "admin" ||
    hotels.some((hotel) => hotel.can_manage);

  return (
    <HotelManager
      canManage={canManage}
      hotels={hotels}
      organizationId={organization.id}
    />
  );
}
