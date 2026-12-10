import Link from "next/link";
import { redirect } from "next/navigation";

import { RevenueAssistant } from "@/components/app/revenue-assistant";
import { AgentIcon, ArrowIcon } from "@/components/icons";
import {
  ApiError,
  fetchAgentStatus,
  getAgentConversation,
  listAgentApprovals,
  listAgentConversations,
  listHotels,
  type AgentApprovalSummary,
  type AgentConversationDetail,
  type AgentConversationSummary,
  type AgentProviderStatus,
} from "@/lib/api";
import { getMe, requireAuth } from "@/lib/auth";

export const metadata = { title: "AI Insights" };
export const instant = false;

const inputClass =
  "mt-1.5 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none";

const SUGGESTED_QUESTIONS = [
  "How did revenue performance look over the last 30 days?",
  "What does the latest demand forecast show for the next 30 days?",
  "How is cancellation risk distributed across future bookings?",
  "Compare the conservative, balanced and aggressive pricing strategies.",
];

type SearchParams = { hotel?: string; conversation?: string };

export default async function AiInsightsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParams>;
}) {
  const query = await searchParams;
  const { accessToken } = await requireAuth();
  if (!accessToken) {
    redirect("/login");
  }

  const me = await getMe(accessToken);
  const organization = me.organizations[0];
  if (!organization) {
    redirect("/onboarding");
  }
  const hotels = await listHotels(accessToken, organization.id, false);
  if (hotels.length === 0) {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-semibold tracking-tight text-ink">AI Insights</h1>
        <section className="rounded-lg border border-line bg-surface px-5 py-12 text-center">
          <p className="text-sm font-semibold text-ink">No hotel to analyse</p>
          <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
            Create a hotel, import booking history, and train the forecasting, cancellation and
            pricing models before asking the revenue assistant.
          </p>
          <Link
            className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-primary hover:underline"
            href="/dashboard/hotels"
          >
            Manage hotels
            <ArrowIcon className="h-3.5 w-3.5" />
          </Link>
        </section>
      </div>
    );
  }

  const selectedHotel = hotels.find((hotel) => hotel.id === query.hotel) ?? hotels[0];

  let provider: AgentProviderStatus | null = null;
  let conversations: AgentConversationSummary[] = [];
  let approvals: AgentApprovalSummary[] = [];
  let detail: AgentConversationDetail | null = null;
  let loadError: string | null = null;

  try {
    provider = await fetchAgentStatus(accessToken, selectedHotel.id);
    conversations = await listAgentConversations(accessToken, selectedHotel.id);
    approvals = await listAgentApprovals(accessToken, selectedHotel.id);
    if (query.conversation) {
      try {
        detail = await getAgentConversation(
          accessToken,
          selectedHotel.id,
          query.conversation,
        );
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) {
          detail = null;
        } else {
          throw error;
        }
      }
    }
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      redirect("/login");
    }
    loadError = error instanceof Error ? error.message : "The assistant could not be loaded.";
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted">
            Revenue intelligence
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">AI Insights</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
            Ask questions about stored performance and model output. Every number comes from a
            deterministic, allowlisted tool that cites its source, date range and model version.
            Advancing a pricing plan requires owner or admin approval.
          </p>
        </div>
        <Link
          className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-canvas"
          href="/dashboard/pricing"
        >
          <AgentIcon className="h-3.5 w-3.5" />
          Review pricing
        </Link>
      </div>

      <section className="rounded-lg border border-line bg-surface px-5 py-4">
        <form
          action="/dashboard/ai-insights"
          className="flex flex-wrap items-end gap-3"
          method="get"
        >
          <div className="min-w-56">
            <label className="text-xs font-medium text-muted" htmlFor="agent-hotel">
              Hotel
            </label>
            <select
              className={inputClass}
              defaultValue={selectedHotel.id}
              id="agent-hotel"
              name="hotel"
            >
              {hotels.map((hotel) => (
                <option key={hotel.id} value={hotel.id}>
                  {hotel.name} · {hotel.currency}
                </option>
              ))}
            </select>
          </div>
          <button
            className="inline-flex items-center gap-2 rounded-md border border-line bg-surface px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-canvas"
            type="submit"
          >
            <AgentIcon className="h-3.5 w-3.5" />
            Apply hotel
          </button>
        </form>
      </section>

      {loadError ? (
        <section className="rounded-lg border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
          {loadError}
        </section>
      ) : provider ? (
        <RevenueAssistant
          approvals={approvals}
          canManage={selectedHotel.can_manage}
          conversations={conversations}
          hotelCurrency={selectedHotel.currency}
          hotelId={selectedHotel.id}
          initialConversation={detail}
          key={detail?.conversation.id ?? "new"}
          provider={provider}
          suggested={SUGGESTED_QUESTIONS}
        />
      ) : null}
    </div>
  );
}
