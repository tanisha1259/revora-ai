"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { AgentIcon, CheckIcon, PlusIcon, ShieldIcon } from "@/components/icons";
import { MarkdownText } from "@/components/app/markdown-text";
import {
  ApiError,
  askAgent,
  decideAgentApproval,
  type AgentApprovalSummary,
  type AgentConversationDetail,
  type AgentConversationSummary,
  type AgentEvidence,
  type AgentMessageSummary,
  type AgentProposedAction,
  type AgentProviderStatus,
  type AgentToolRun,
} from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { createBrowserSupabaseClient } from "@/lib/supabase/client";

async function readAccessToken() {
  const supabase = createBrowserSupabaseClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  return session?.access_token ?? null;
}

function modeLabel(mode: string | null | undefined) {
  if (mode === "llm") return "LLM narration";
  if (mode === "guided_fallback") return "Guided fallback · not LLM-powered";
  return "Guided deterministic · not LLM-powered";
}

function statusClass(status: string) {
  if (status === "pending") return "border-amber-200 bg-warning-soft text-warning";
  if (status === "approved" || status === "completed")
    return "border-primary/30 bg-primary-soft text-primary";
  if (status === "failed" || status === "rejected")
    return "border-red-200 bg-red-50 text-red-700";
  return "border-line bg-canvas text-muted";
}

function toolStatusClass(status: AgentToolRun["status"]) {
  if (status === "ok") return "text-primary";
  if (status === "empty") return "text-muted";
  if (status === "rejected") return "text-warning";
  return "text-red-700";
}

export function RevenueAssistant({
  hotelId,
  hotelCurrency,
  canManage,
  provider,
  initialConversation,
  conversations,
  approvals: initialApprovals,
  suggested,
}: {
  hotelId: string;
  hotelCurrency: string;
  canManage: boolean;
  provider: AgentProviderStatus;
  initialConversation: AgentConversationDetail | null;
  conversations: AgentConversationSummary[];
  approvals: AgentApprovalSummary[];
  suggested: string[];
}) {
  const router = useRouter();
  const [messages, setMessages] = useState<AgentMessageSummary[]>(
    initialConversation?.messages ?? [],
  );
  const [conversationId, setConversationId] = useState<string | null>(
    initialConversation?.conversation.id ?? null,
  );
  const [approvals, setApprovals] = useState<AgentApprovalSummary[]>(initialApprovals);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [decisionBusy, setDecisionBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const pendingId = useRef(0);
  const [serverApprovals, setServerApprovals] = useState(initialApprovals);
  const [serverConversation, setServerConversation] = useState(initialConversation);

  // Reconcile server refreshes during render rather than in an effect so the
  // conversation and approval history update in the same paint.
  if (serverApprovals !== initialApprovals) {
    setServerApprovals(initialApprovals);
    setApprovals(initialApprovals);
  }
  if (serverConversation !== initialConversation) {
    setServerConversation(initialConversation);
    if (initialConversation) {
      setConversationId(initialConversation.conversation.id);
      setMessages(initialConversation.messages);
    } else {
      setConversationId(null);
      setMessages([]);
    }
  }

  const pending = approvals.find((item) => item.status === "pending") ?? null;

  function approvalFor(action: AgentProposedAction): AgentApprovalSummary | null {
    return approvals.find((item) => item.action.parameter_hash === action.parameter_hash) ?? null;
  }

  async function handleAsk(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setBusy(true);
    setError(null);
    setNote(null);
    const token = await readAccessToken();
    if (!token) {
      router.replace("/login");
      setBusy(false);
      return;
    }
    const tempId = `pending-${pendingId.current}`;
    pendingId.current += 1;
    const optimistic: AgentMessageSummary = {
      id: tempId,
      conversation_id: conversationId ?? "",
      role: "user",
      content: trimmed,
      mode: null,
      evidence: [],
      tool_runs: [],
      proposed_action: null,
      created_at: "",
    };
    setMessages((previous) => [...previous, optimistic]);
    setInput("");
    try {
      const result = await askAgent(token, hotelId, trimmed, conversationId);
      setConversationId(result.conversation.id);
      setMessages((previous) => [
        ...previous.filter((message) => message.id !== tempId),
        result.user_message,
        result.assistant_message,
      ]);
      if (result.approval) {
        const approval = result.approval;
        setApprovals((previous) => [
          approval,
          ...previous.filter((item) => item.id !== approval.id),
        ]);
        setNote("A pricing generation proposal is waiting for owner or admin approval.");
      }
      const nextConversationId = result.conversation.id;
      if (conversationId === nextConversationId) {
        router.refresh();
      } else {
        router.replace(
          `/dashboard/ai-insights?hotel=${hotelId}&conversation=${nextConversationId}`,
        );
      }
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setMessages((previous) => previous.filter((message) => message.id !== tempId));
      setInput(trimmed);
      setError(caught instanceof Error ? caught.message : "The assistant could not respond.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDecision(approval: AgentApprovalSummary, decision: "approved" | "rejected") {
    if (decisionBusy) return;
    setDecisionBusy(approval.id);
    setError(null);
    setNote(null);
    const token = await readAccessToken();
    if (!token) {
      router.replace("/login");
      setDecisionBusy(null);
      return;
    }
    try {
      const updated = await decideAgentApproval(token, hotelId, approval.id, decision);
      setApprovals((previous) =>
        previous.map((item) => (item.id === updated.id ? updated : item)),
      );
      setNote(
        updated.status === "rejected"
          ? "Proposal rejected. No pricing run was created."
          : updated.status === "failed"
            ? "Approved, but the action failed during revalidation. No new plan was written."
            : "Approved. Models and constraints were revalidated and the pricing run was generated.",
      );
      router.refresh();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        caught instanceof Error ? caught.message : "The approval decision could not be saved.",
      );
    } finally {
      setDecisionBusy(null);
    }
  }

  function startNewConversation() {
    setMessages([]);
    setConversationId(null);
    setInput("");
    setError(null);
    setNote(null);
    router.replace(`/dashboard/ai-insights?hotel=${hotelId}`);
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[280px_1fr]">
      <aside className="space-y-6">
        <section className="overflow-hidden rounded-lg border border-line bg-surface">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold text-ink">Conversations</h2>
            <button
              className="inline-flex items-center gap-1 rounded border border-line bg-surface px-2 py-1 text-[11px] font-semibold text-ink transition hover:bg-canvas"
              onClick={startNewConversation}
              type="button"
            >
              <PlusIcon className="h-3 w-3" />
              New
            </button>
          </div>
          {conversations.length === 0 ? (
            <p className="px-4 py-4 text-xs leading-5 text-muted">
              No saved conversations yet. Ask a question to start one.
            </p>
          ) : (
            <ul className="divide-y divide-line">
              {conversations.map((conversation) => {
                const active = conversation.id === conversationId;
                return (
                  <li key={conversation.id}>
                    <Link
                      className={`block px-4 py-3 transition hover:bg-canvas ${
                        active ? "bg-primary-soft" : ""
                      }`}
                      href={`/dashboard/ai-insights?hotel=${hotelId}&conversation=${conversation.id}`}
                    >
                      <span className="block truncate text-xs font-semibold text-ink">
                        {conversation.title}
                      </span>
                      <span className="mt-1 block text-[11px] text-muted">
                        {formatDateTime(conversation.updated_at)}
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="overflow-hidden rounded-lg border border-line bg-surface">
          <div className="border-b border-line px-4 py-3">
            <h2 className="text-sm font-semibold text-ink">Approval history</h2>
          </div>
          {approvals.length === 0 ? (
            <p className="px-4 py-4 text-xs leading-5 text-muted">
              Proposals appear here after the assistant suggests an action.
            </p>
          ) : (
            <ul className="divide-y divide-line">
              {approvals.map((approval) => (
                <li className="px-4 py-3" key={approval.id}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-ink">
                      {approval.action.title}
                    </span>
                    <span
                      className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${statusClass(
                        approval.status,
                      )}`}
                    >
                      {approval.status}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-muted">
                    {formatDateTime(approval.created_at)}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </aside>

      <div className="space-y-4">
        <section
          className={`flex flex-col gap-2 rounded-lg border px-4 py-3 text-xs sm:flex-row sm:items-center sm:justify-between ${
            provider.configured
              ? "border-line bg-surface text-muted"
              : "border-amber-200 bg-warning-soft text-warning"
          }`}
        >
          <span className="flex items-center gap-2 font-semibold">
            <span
              className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                provider.configured
                  ? "border-primary/30 bg-primary-soft text-primary"
                  : "border-amber-300 bg-surface/70"
              }`}
            >
              {provider.configured ? "LLM" : "Guided"}
            </span>
            {provider.configured
              ? `${provider.provider}${provider.model ? ` · ${provider.model}` : ""}`
              : "Guided analysis mode"}
          </span>
          <span className="leading-5">{provider.message}</span>
        </section>

        {pending ? (
          <section className="rounded-lg border border-amber-200 bg-warning-soft px-4 py-3 text-xs text-warning">
            <p className="flex items-center gap-2 font-semibold">
              <ShieldIcon className="h-4 w-4" />
              Pending approval: {pending.action.title}
            </p>
            <p className="mt-1 leading-5">
              {pending.action.description} Nothing is generated until an owner or admin approves.
            </p>
          </section>
        ) : null}

        {error ? (
          <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700" role="alert">
            {error}
          </p>
        ) : null}
        {note ? (
          <p className="rounded-lg border border-line bg-surface px-4 py-3 text-xs text-muted" role="status">
            {note}
          </p>
        ) : null}

        <section className="rounded-lg border border-line bg-surface">
          <div className="flex items-center justify-between border-b border-line px-5 py-3">
            <h2 className="text-sm font-semibold text-ink">
              {conversationId ? "Conversation" : "New conversation"}
            </h2>
            <span className="text-[11px] text-muted">{hotelCurrency}</span>
          </div>

          <div className="space-y-5 px-5 py-5">
            {messages.length === 0 ? (
              <div className="py-8 text-center">
                <span className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-line bg-canvas text-primary">
                  <AgentIcon className="h-5 w-5" />
                </span>
                <p className="mt-4 text-sm font-semibold text-ink">
                  Ask about revenue, demand, cancellations or pricing
                </p>
                <p className="mx-auto mt-2 max-w-md text-xs leading-5 text-muted">
                  Analysis is read-only. Generating a pricing plan is proposed first and needs
                  approval before any run is created.
                </p>
              </div>
            ) : (
              messages.map((message) => (
                <MessageBubble
                  approvalFor={approvalFor}
                  canManage={canManage}
                  decisionBusy={decisionBusy}
                  key={message.id}
                  message={message}
                  onDecision={handleDecision}
                />
              ))
            )}
            {busy ? (
              <p className="text-xs text-muted" role="status">
                Running allowlisted tools and grounding the answer…
              </p>
            ) : null}
          </div>

          <div className="border-t border-line px-5 py-4">
            <div className="flex flex-wrap gap-2">
              {suggested.map((question) => (
                <button
                  className="rounded border border-line bg-canvas px-2.5 py-1 text-[11px] text-muted transition hover:border-line-strong hover:text-ink disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={busy}
                  key={question}
                  onClick={() => handleAsk(question)}
                  type="button"
                >
                  {question}
                </button>
              ))}
            </div>
            <form
              className="mt-3"
              onSubmit={(event) => {
                event.preventDefault();
                handleAsk(input);
              }}
            >
              <label className="sr-only" htmlFor="agent-input">
                Your question
              </label>
              <textarea
                className="w-full rounded-md border border-line bg-surface px-3 py-2 text-sm text-ink shadow-sm transition focus:border-primary focus:ring-2 focus:ring-primary/15 focus:outline-none"
                id="agent-input"
                maxLength={4000}
                onChange={(event) => setInput(event.target.value)}
                placeholder="e.g. How did occupancy and revenue compare last month?"
                rows={2}
                value={input}
              />
              <div className="mt-2 flex items-center justify-between gap-3">
                <p className="text-[11px] text-muted">
                  Read-only analysis · figures are simulated from stored models
                </p>
                <button
                  className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={busy || !input.trim()}
                  type="submit"
                >
                  {busy ? "Analysing…" : "Ask assistant"}
                </button>
              </div>
            </form>
          </div>
        </section>
      </div>
    </div>
  );
}

function MessageBubble({
  message,
  canManage,
  decisionBusy,
  approvalFor,
  onDecision,
}: {
  message: AgentMessageSummary;
  canManage: boolean;
  decisionBusy: string | null;
  approvalFor: (action: AgentProposedAction) => AgentApprovalSummary | null;
  onDecision: (approval: AgentApprovalSummary, decision: "approved" | "rejected") => void;
}) {
  const isUser = message.role === "user";
  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-lg bg-primary-soft px-4 py-3 text-sm leading-6 text-ink">
          {message.content}
        </div>
      </div>
    );
  }

  const approval = message.proposed_action ? approvalFor(message.proposed_action) : null;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <span className="flex h-6 w-6 items-center justify-center rounded bg-primary-soft text-primary">
          <AgentIcon className="h-3.5 w-3.5" />
        </span>
        <span className="text-[11px] font-medium text-muted">{modeLabel(message.mode)}</span>
      </div>
      <MarkdownText content={message.content} />

      {message.tool_runs.length ? (
        <div className="rounded-md border border-line bg-canvas px-3 py-2">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-muted">
            Tool execution
          </p>
          <ul className="mt-1.5 space-y-1">
            {message.tool_runs.map((run, index) => (
              <li className="flex flex-wrap items-center gap-2 text-[11px]" key={`${run.tool}-${index}`}>
                <span className="font-semibold text-ink">{run.tool}</span>
                <span className={`font-medium ${toolStatusClass(run.status)}`}>{run.status}</span>
                <span className="text-muted">{run.summary}</span>
                <span className="text-muted/70">
                  {formatNumber(run.evidence_count)} evidence · {formatNumber(run.duration_ms)} ms
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {message.evidence.length ? <EvidenceList items={message.evidence} /> : null}

      {message.proposed_action ? (
        <ProposedActionCard
          action={message.proposed_action}
          approval={approval}
          canManage={canManage}
          decisionBusy={decisionBusy}
          onDecision={onDecision}
        />
      ) : null}
    </div>
  );
}

function EvidenceList({ items }: { items: AgentEvidence[] }) {
  return (
    <div className="rounded-md border border-line bg-surface">
      <p className="border-b border-line px-3 py-2 text-[10px] font-semibold uppercase tracking-wide text-muted">
        Evidence
      </p>
      <ul className="divide-y divide-line">
        {items.map((item, index) => (
          <li className="px-3 py-2.5" key={`${item.source}-${item.label}-${index}`}>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="text-xs font-semibold text-ink">{item.label}</span>
              <span className="tabular text-xs text-ink">{item.value}</span>
            </div>
            <p className="mt-1 text-[11px] text-muted">
              {item.source}
              {item.date_range ? ` · ${item.date_range}` : ""}
              {item.model_version ? ` · ${item.model_version}` : ""}
            </p>
            {item.link ? (
              <Link
                className="mt-1 inline-flex text-[11px] font-medium text-primary hover:underline"
                href={item.link}
              >
                Open dashboard view
              </Link>
            ) : null}
            {item.limitations.length ? (
              <p className="mt-1 text-[11px] text-muted/80">{item.limitations.join(" ")}</p>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function ProposedActionCard({
  action,
  approval,
  canManage,
  decisionBusy,
  onDecision,
}: {
  action: AgentProposedAction;
  approval: AgentApprovalSummary | null;
  canManage: boolean;
  decisionBusy: string | null;
  onDecision: (approval: AgentApprovalSummary, decision: "approved" | "rejected") => void;
}) {
  const status = approval?.status ?? "pending";
  const horizon = action.parameters.horizon_days;
  return (
    <div className="rounded-md border border-line bg-surface px-3 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-xs font-semibold text-ink">
          <ShieldIcon className="h-4 w-4 text-primary" />
          Proposed action · {action.title}
        </span>
        <span
          className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${statusClass(
            status,
          )}`}
        >
          {status}
        </span>
      </div>
      <p className="mt-1.5 text-xs leading-5 text-muted">{action.description}</p>
      <p className="mt-1 text-[11px] text-muted">
        Immutable parameters:{" "}
        {horizon ? `horizon ${String(horizon)} days` : JSON.stringify(action.parameters)}
      </p>
      {approval && status === "pending" ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            className="inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
            disabled={!canManage || decisionBusy === approval.id}
            onClick={() => onDecision(approval, "approved")}
            type="button"
          >
            <CheckIcon className="h-3.5 w-3.5" />
            {decisionBusy === approval.id ? "Working…" : "Approve and generate"}
          </button>
          <button
            className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-3 py-1.5 text-xs font-semibold text-ink transition hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-60"
            disabled={!canManage || decisionBusy === approval.id}
            onClick={() => onDecision(approval, "rejected")}
            type="button"
          >
            Reject
          </button>
          {!canManage ? (
            <span className="text-[11px] text-muted">
              Only an organization owner or admin can decide.
            </span>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
