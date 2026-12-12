export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8001"
).replace(/\/+$/, "");

export type ApiHealth = {
  status: string;
  service: string;
  version: string;
};

export type OrganizationSummary = {
  id: string;
  name: string;
  role: string;
  created_at: string;
};

export type MeResponse = {
  user: {
    id: string;
    email: string | null;
    full_name: string | null;
  };
  profile: {
    id: string;
    full_name: string | null;
    avatar_url: string | null;
  };
  organizations: OrganizationSummary[];
};

export type HotelSummary = {
  id: string;
  organization_id: string;
  name: string;
  location: string;
  timezone: string;
  currency: string;
  room_capacity: number;
  is_active: boolean;
  can_manage: boolean;
  created_at: string;
  updated_at: string;
};

export type HotelInput = {
  organization_id: string;
  name: string;
  location: string;
  timezone: string;
  currency: string;
  room_capacity: number;
  is_active: boolean;
};

export type HotelUpdate = Partial<Omit<HotelInput, "organization_id">>;

export type BookingRow = {
  external_booking_id: string;
  booking_date: string;
  arrival_date: string;
  departure_date: string;
  status: string;
  room_quantity: number;
  /** Decimal string from the API (for example "10000.00"); never a float. */
  adr: string;
  currency: string;
  market_segment: string;
  room_type: string;
  channel: string;
};

export type BookingPreviewError = {
  row: number;
  message: string;
};

export type BookingPreviewSummary = {
  filename: string;
  row_count: number;
  valid_count: number;
  duplicate_count: number;
  invalid_count: number;
  errors: BookingPreviewError[];
  sample: BookingRow[];
};

export type BookingImportSummary = {
  import_id: string;
  filename: string;
  source: string;
  data_label: string;
  row_count: number;
  imported_count: number;
  duplicate_count: number;
  created_at: string;
};

export type BookingImportHistoryItem = {
  id: string;
  filename: string;
  source: string;
  data_label: string;
  row_count: number;
  imported_count: number;
  duplicate_count: number;
  created_at: string;
};

export type SyntheticReplaceSummary = {
  deleted_bookings: number;
  deleted_imports: number;
  import_summary: BookingImportSummary;
};

export type ReservationSummary = BookingRow & {
  id: string;
  source: string;
  data_label: string;
  version: number;
  created_at: string;
  updated_at: string;
  last_event_source: string | null;
};

export type ReservationAuditEntry = {
  id: string;
  event_type: string;
  actor_type: string;
  actor_label: string | null;
  summary: string;
  changes: Record<string, unknown>;
  created_at: string;
};

export type ReservationDetail = ReservationSummary & {
  audit: ReservationAuditEntry[];
};

export type ReservationListResponse = {
  items: ReservationSummary[];
  total: number;
  page: number;
  page_size: number;
  last_synchronization_at: string | null;
  latest_booking_change_at: string | null;
};

export type ReservationInput = {
  external_booking_id?: string | null;
  booking_date: string;
  arrival_date: string;
  departure_date: string;
  status: string;
  room_quantity: number;
  /** Decimal string, for example "10000.00", to preserve cents exactly. */
  adr: string;
  market_segment: string;
  room_type: string;
  channel: string;
};

export type ReservationUpdate = Partial<Omit<ReservationInput, "external_booking_id">>;

export type IntegrationCredentialSummary = {
  id: string;
  name: string;
  key_prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

export type IntegrationCredentialCreated = IntegrationCredentialSummary & {
  key: string;
};

export type IntegrationEventSummary = {
  id: string;
  event_id: string;
  event_type: string;
  event_timestamp: string;
  source: string;
  external_booking_id: string;
  status: string;
  message: string | null;
  booking_id: string | null;
  processed_at: string | null;
  created_at: string;
};

export type IntegrationStatus = {
  last_successful_sync_at: string | null;
  latest_event_at: string | null;
  events: IntegrationEventSummary[];
};

export type DataFreshness = {
  latest_booking_change_at: string | null;
  forecast_trained_at: string | null;
  cancellation_trained_at: string | null;
  pricing_generated_at: string | null;
  bookings_newer_than_forecast: boolean;
  bookings_newer_than_cancellation: boolean;
  bookings_newer_than_pricing: boolean;
};

export type MetricSet = {
  occupancy: number;
  adr: number;
  revpar: number;
  room_revenue: number;
  room_nights: number;
  available_room_nights: number;
};

export type AnalyticsKpis = {
  realized: MetricSet;
  booked: MetricSet;
  booking_volume: number;
  cancelled_bookings: number;
  no_show_bookings: number;
  cancellation_rate: number;
  no_show_rate: number;
  average_lead_time_days: number;
  average_length_of_stay_nights: number;
};

export type TrendPoint = {
  date: string;
  realized_room_nights: number;
  booked_room_nights: number;
  realized_revenue: number;
  booked_revenue: number;
  realized_occupancy: number;
  booked_occupancy: number;
  realized_adr: number;
  booked_adr: number;
  realized_revpar: number;
  booked_revpar: number;
};

export type MonthlyPoint = {
  month: string;
  realized_room_nights: number;
  booked_room_nights: number;
  realized_revenue: number;
  booked_revenue: number;
  realized_occupancy: number;
  booked_occupancy: number;
  realized_adr: number;
  booked_adr: number;
  realized_revpar: number;
  booked_revpar: number;
};

export type BreakdownRow = {
  key: string;
  booking_count: number;
  room_nights: number;
  room_revenue: number;
  adr: number;
};

export type AnalyticsResponse = {
  hotel: {
    id: string;
    name: string;
    timezone: string;
    room_capacity: number;
    location: string;
  };
  start_date: string;
  end_date: string;
  days: number;
  currency: string;
  data_labels: string[];
  kpis: AnalyticsKpis;
  daily: TrendPoint[];
  monthly: MonthlyPoint[];
  market_segments: BreakdownRow[];
  channels: BreakdownRow[];
  assumptions: string[];
};

export type ErrorMetrics = {
  mae: number;
  rmse: number;
  wape: number;
};

export type ForecastMetrics = {
  validation: Record<string, ErrorMetrics>;
  test: Record<string, ErrorMetrics>;
  selected_model: string;
  selected_reason: string;
  uncertainty_half_width: number;
  evaluation_version?: string | null;
  selection_split?: string | null;
  recursive_backtest?: Record<string, unknown> | null;
};

export type ForecastModelSummary = {
  id: string;
  version: number;
  model_name: string;
  horizon_days: number;
  training_cutoff: string;
  trained_at: string;
  feature_schema: Record<string, unknown>;
  metrics: ForecastMetrics;
  data_labels: string[];
  is_stale: boolean;
  stale_reason: string | null;
};

export type ForecastHistoryPoint = {
  date: string;
  room_nights: number;
  occupancy: number;
};

export type ForecastPoint = {
  date: string;
  predicted_room_nights: number;
  lower_bound: number;
  upper_bound: number;
  baseline_room_nights: number;
  predicted_occupancy: number;
  capacity_limited: boolean;
};

export type ForecastResponse = {
  hotel: {
    id: string;
    name: string;
    timezone: string;
    room_capacity: number;
    currency: string;
    location: string;
  };
  model: ForecastModelSummary | null;
  history: ForecastHistoryPoint[];
  forecast: ForecastPoint[];
  assumptions: string[];
};

export type ClassificationMetrics = {
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number | null;
  pr_auc: number | null;
  brier: number;
  log_loss: number;
};

export type CancellationMetrics = {
  validation: Record<string, ClassificationMetrics>;
  test: Record<string, ClassificationMetrics>;
  selected_model: string;
  selected_reason: string;
  threshold: number;
  positive_rate: number;
  sample_counts: Record<string, number>;
  evaluation_version?: string | null;
  selection_split?: string | null;
};

export type CancellationModelSummary = {
  id: string;
  version: number;
  model_name: string;
  training_cutoff: string;
  trained_at: string;
  feature_schema: Record<string, unknown>;
  metrics: CancellationMetrics;
  data_labels: string[];
  is_stale: boolean;
  stale_reason: string | null;
};

export type FeatureFactor = {
  feature: string;
  direction: string;
  contribution: number;
};

export type RiskBooking = {
  booking_id: string;
  arrival_date: string;
  departure_date: string;
  stay_nights: number;
  lead_time_days: number;
  room_quantity: number;
  adr: number;
  market_segment: string;
  channel: string;
  room_type: string;
  probability: number;
  risk_level: string;
  factors: FeatureFactor[];
};

export type RiskDistribution = {
  high: number;
  medium: number;
  low: number;
  total: number;
  average_probability: number;
};

export type CancellationResponse = {
  hotel: {
    id: string;
    name: string;
    timezone: string;
    room_capacity: number;
    currency: string;
    location: string;
  };
  model: CancellationModelSummary | null;
  distribution: RiskDistribution;
  bookings: RiskBooking[];
  risk_bands: Record<string, number>;
  assumptions: string[];
  total_matching: number;
  limit: number;
  offset: number;
  scored_total: number;
  scoring_limit: number;
  scoring_scope: string;
};

export type PricingConstraints = {
  min_rate: number;
  max_rate: number;
  max_change_pct: number;
  elasticity: number;
  rounding: "none" | "0.5" | "1" | "5" | "10";
  strategy: "conservative" | "balanced" | "aggressive";
};

export type PricingConfigResponse = {
  constraints: PricingConstraints;
  persisted: boolean;
  can_manage: boolean;
  updated_at: string | null;
};

export type PricingModelInfo = {
  forecast_run_id: string;
  forecast_version: number;
  forecast_model_name: string;
  forecast_training_cutoff: string;
  forecast_is_stale: boolean;
  forecast_stale_reason: string | null;
  cancellation_run_id: string | null;
  cancellation_version: number | null;
  cancellation_model_name: string | null;
  cancellation_training_cutoff: string | null;
  cancellation_is_stale: boolean | null;
  cancellation_reliable: boolean;
  cancellation_reliability_reason: string | null;
  cancellation_roc_auc: number | null;
  cancellation_brier_skill: number | null;
};

export type PricingRecommendation = {
  date: string;
  reference_rate: number;
  recommended_rate: number;
  change_pct: number;
  demand_basis: string;
  demand_multiplier: number;
  forecast_room_nights: number;
  existing_rooms: number;
  expected_incremental_rooms: number;
  expected_occupancy: number;
  baseline_revenue: number;
  recommended_revenue: number;
  revenue_change: number;
  capacity_limited: boolean;
  explanation: string;
};

export type PricingSensitivityPoint = {
  elasticity: number;
  baseline_revenue: number;
  recommended_revenue: number;
  revenue_change: number;
};

export type PricingSummary = {
  horizon_days: number;
  strategy: string;
  reference_rate: number;
  average_reference_rate: number;
  average_recommended_rate: number;
  baseline_revenue: number;
  recommended_revenue: number;
  revenue_change: number;
  revenue_change_pct: number;
  days_priced: number;
  capacity_limited_days: number;
  held_days: number;
};

export type PricingRunSummary = {
  id: string;
  version: number;
  horizon_days: number;
  strategy: string;
  as_of: string;
  created_at: string;
};

export type PricingScenario = {
  strategy: string;
  native_demand_basis: string;
  common_demand_basis: string;
  average_recommended_rate: number;
  baseline_revenue: number;
  recommended_revenue: number;
  revenue_change: number;
  revenue_change_pct: number;
  held_days: number;
  native_revenue_change_pct: number;
};

export type PricingResponse = {
  hotel: {
    id: string;
    name: string;
    timezone: string;
    room_capacity: number;
    currency: string;
    location: string;
  };
  config: PricingConfigResponse;
  model: PricingModelInfo | null;
  run: PricingRunSummary | null;
  summary: PricingSummary | null;
  recommendations: PricingRecommendation[];
  scenarios: PricingScenario[];
  sensitivity: PricingSensitivityPoint[];
  assumptions: string[];
  warnings: string[];
  data_labels: string[];
};

export type AgentMode = "llm" | "guided" | "guided_fallback";
export type AgentApprovalStatus =
  | "pending"
  | "approved"
  | "rejected"
  | "expired"
  | "completed"
  | "failed";

export type AgentEvidence = {
  source: string;
  label: string;
  value: string;
  date_range: string | null;
  model_version: string | null;
  link: string | null;
  data_labels: string[];
  limitations: string[];
};

export type AgentToolRun = {
  tool: string;
  status: "ok" | "empty" | "error" | "rejected";
  summary: string;
  evidence_count: number;
  duration_ms: number;
  error_code: string | null;
};

export type AgentProposedAction = {
  kind: "pricing_recommendation_generation";
  title: string;
  description: string;
  parameters: Record<string, unknown>;
  parameter_hash: string;
};

export type AgentProviderStatus = {
  configured: boolean;
  mode: "llm" | "guided";
  provider: string;
  model: string | null;
  base_url: string | null;
  message: string;
  limits: Record<string, number>;
};

export type AgentConversationSummary = {
  id: string;
  hotel_id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type AgentMessageSummary = {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  mode: string | null;
  evidence: AgentEvidence[];
  tool_runs: AgentToolRun[];
  proposed_action: AgentProposedAction | null;
  created_at: string;
};

export type AgentRunSummary = {
  id: string;
  conversation_id: string;
  mode: string;
  status: string;
  provider: string | null;
  model: string | null;
  prompt_version: string | null;
  iterations: number;
  tool_call_count: number;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  error_code: string | null;
  created_at: string;
  completed_at: string | null;
};

export type AgentApprovalSummary = {
  id: string;
  conversation_id: string;
  run_id: string;
  action: AgentProposedAction;
  status: AgentApprovalStatus;
  requested_by: string;
  decided_by: string | null;
  decided_at: string | null;
  expires_at: string;
  executed_run_id: string | null;
  execution_result: Record<string, unknown>;
  error_code: string | null;
  created_at: string;
};

export type AgentQueryResponse = {
  conversation: AgentConversationSummary;
  user_message: AgentMessageSummary;
  assistant_message: AgentMessageSummary;
  run: AgentRunSummary;
  approval: AgentApprovalSummary | null;
};

export type AgentConversationDetail = {
  conversation: AgentConversationSummary;
  messages: AgentMessageSummary[];
  approvals: AgentApprovalSummary[];
  pending_approval: AgentApprovalSummary | null;
};

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const configuredTimeout = Number(process.env.NEXT_PUBLIC_API_TIMEOUT_MS ?? "180000");
const API_REQUEST_TIMEOUT_MS = Number.isFinite(configuredTimeout)
  ? Math.min(Math.max(configuredTimeout, 10_000), 300_000)
  : 180000;
const GET_RETRY_DELAYS_MS = [800, 2400];

function retryableStatus(status: number): boolean {
  return status === 502 || status === 503 || status === 504;
}

async function apiErrorFrom(response: Response): Promise<ApiError> {
  let message = "The request could not be completed.";
  let code = "request_failed";
  try {
    const body = (await response.json()) as {
      error?: { message?: string; code?: string };
    };
    message = body.error?.message ?? message;
    code = body.error?.code ?? code;
  } catch {
    // Keep the generic message for non-JSON failures.
  }
  return new ApiError(message, code, response.status);
}

async function requestOnce<T>(
  path: string,
  accessToken: string,
  init: RequestInit,
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), API_REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      cache: "no-store",
      signal: controller.signal,
      headers: {
        Authorization: `Bearer ${accessToken}`,
        ...(typeof init.body === "string" ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });

    if (!response.ok) {
      throw await apiErrorFrom(response);
    }

    return (await response.json()) as T;
  } catch (caught) {
    if (caught instanceof ApiError) {
      throw caught;
    }
    if (
      typeof caught === "object" &&
      caught !== null &&
      "name" in caught &&
      caught.name === "AbortError"
    ) {
      throw new ApiError(
        "The API took too long to respond. Try again in a moment.",
        "api_timeout",
        504,
      );
    }
    throw new ApiError(
      "The API is starting or temporarily unavailable. Retry in a moment.",
      "api_unavailable",
      503,
    );
  } finally {
    clearTimeout(timeout);
  }
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

export async function fetchApiHealth(signal?: AbortSignal): Promise<ApiHealth> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(`Health check failed with status ${response.status}`);
  }

  return (await response.json()) as ApiHealth;
}

async function apiFetch<T>(
  path: string,
  accessToken: string,
  init: RequestInit = {},
): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const canRetry = method === "GET" || method === "HEAD";
  const attempts = canRetry ? GET_RETRY_DELAYS_MS.length + 1 : 1;

  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      return await requestOnce<T>(path, accessToken, init);
    } catch (caught) {
      const retryable =
        caught instanceof ApiError &&
        caught.code !== "api_timeout" &&
        retryableStatus(caught.status);
      if (!canRetry || !retryable || attempt >= GET_RETRY_DELAYS_MS.length) {
        throw caught;
      }
      await sleep(GET_RETRY_DELAYS_MS[attempt]);
    }
  }

  throw new ApiError(
    "The API is starting or temporarily unavailable. Retry in a moment.",
    "api_unavailable",
    503,
  );
}

export function fetchMe(accessToken: string): Promise<MeResponse> {
  return apiFetch<MeResponse>("/me", accessToken);
}

export function createOrganization(
  accessToken: string,
  name: string,
): Promise<OrganizationSummary> {
  return apiFetch<OrganizationSummary>("/organizations", accessToken, {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}

export function listHotels(
  accessToken: string,
  organizationId: string,
  includeInactive = true,
): Promise<HotelSummary[]> {
  const query = new URLSearchParams({
    organization_id: organizationId,
    include_inactive: String(includeInactive),
  });
  return apiFetch<HotelSummary[]>(`/hotels?${query}`, accessToken);
}

export function getHotel(
  accessToken: string,
  hotelId: string,
): Promise<HotelSummary> {
  return apiFetch<HotelSummary>(`/hotels/${hotelId}`, accessToken);
}

export function createHotel(
  accessToken: string,
  input: HotelInput,
): Promise<HotelSummary> {
  return apiFetch<HotelSummary>("/hotels", accessToken, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function updateHotel(
  accessToken: string,
  hotelId: string,
  input: HotelUpdate,
): Promise<HotelSummary> {
  return apiFetch<HotelSummary>(`/hotels/${hotelId}`, accessToken, {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export function previewBookings(
  accessToken: string,
  hotelId: string,
  file: File,
): Promise<BookingPreviewSummary> {
  const body = new FormData();
  body.append("file", file);
  return apiFetch<BookingPreviewSummary>(
    `/hotels/${hotelId}/bookings/preview`,
    accessToken,
    { method: "POST", body },
  );
}

export function importBookings(
  accessToken: string,
  hotelId: string,
  file: File,
): Promise<BookingImportSummary> {
  const body = new FormData();
  body.append("file", file);
  return apiFetch<BookingImportSummary>(
    `/hotels/${hotelId}/bookings/import`,
    accessToken,
    { method: "POST", body },
  );
}

export async function downloadSyntheticSample(
  accessToken: string,
  hotelId: string,
): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}/hotels/${hotelId}/bookings/sample.csv`, {
    cache: "no-store",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!response.ok) {
    throw new ApiError("The synthetic sample could not be downloaded.", "download_failed", response.status);
  }
  return response.blob();
}

export function importSyntheticSample(
  accessToken: string,
  hotelId: string,
): Promise<BookingImportSummary> {
  return apiFetch<BookingImportSummary>(
    `/hotels/${hotelId}/bookings/sample`,
    accessToken,
    { method: "POST" },
  );
}

export function replaceSyntheticSample(
  accessToken: string,
  hotelId: string,
  confirm: string,
): Promise<SyntheticReplaceSummary> {
  return apiFetch<SyntheticReplaceSummary>(
    `/hotels/${hotelId}/bookings/synthetic/replace`,
    accessToken,
    { method: "POST", body: JSON.stringify({ confirm }) },
  );
}

export function listBookingImports(
  accessToken: string,
  hotelId: string,
): Promise<BookingImportHistoryItem[]> {
  return apiFetch<BookingImportHistoryItem[]>(
    `/hotels/${hotelId}/bookings/imports`,
    accessToken,
  );
}

export function listReservations(
  accessToken: string,
  hotelId: string,
  params: {
    search?: string;
    status?: string;
    arrivalFrom?: string;
    arrivalTo?: string;
    page?: number;
    pageSize?: number;
  } = {},
): Promise<ReservationListResponse> {
  const query = new URLSearchParams();
  if (params.search) query.set("search", params.search);
  if (params.status) query.set("status", params.status);
  if (params.arrivalFrom) query.set("arrival_from", params.arrivalFrom);
  if (params.arrivalTo) query.set("arrival_to", params.arrivalTo);
  query.set("page", String(params.page ?? 1));
  query.set("page_size", String(params.pageSize ?? 25));
  return apiFetch<ReservationListResponse>(
    `/hotels/${hotelId}/reservations?${query}`,
    accessToken,
  );
}

export function getReservation(
  accessToken: string,
  hotelId: string,
  reservationId: string,
): Promise<ReservationDetail> {
  return apiFetch<ReservationDetail>(
    `/hotels/${hotelId}/reservations/${reservationId}`,
    accessToken,
  );
}

export function createReservation(
  accessToken: string,
  hotelId: string,
  input: ReservationInput,
): Promise<ReservationDetail> {
  return apiFetch<ReservationDetail>(
    `/hotels/${hotelId}/reservations`,
    accessToken,
    { method: "POST", body: JSON.stringify(input) },
  );
}

export function updateReservation(
  accessToken: string,
  hotelId: string,
  reservationId: string,
  input: ReservationUpdate,
): Promise<ReservationDetail> {
  return apiFetch<ReservationDetail>(
    `/hotels/${hotelId}/reservations/${reservationId}`,
    accessToken,
    { method: "PATCH", body: JSON.stringify(input) },
  );
}

export function cancelReservation(
  accessToken: string,
  hotelId: string,
  reservationId: string,
): Promise<ReservationDetail> {
  return apiFetch<ReservationDetail>(
    `/hotels/${hotelId}/reservations/${reservationId}/cancel`,
    accessToken,
    { method: "POST" },
  );
}

export function fetchFreshness(
  accessToken: string,
  hotelId: string,
): Promise<DataFreshness> {
  return apiFetch<DataFreshness>(
    `/analytics/freshness?hotel_id=${hotelId}`,
    accessToken,
  );
}

export function listIntegrationCredentials(
  accessToken: string,
  hotelId: string,
): Promise<IntegrationCredentialSummary[]> {
  return apiFetch<IntegrationCredentialSummary[]>(
    `/hotels/${hotelId}/integrations/credentials`,
    accessToken,
  );
}

export function createIntegrationCredential(
  accessToken: string,
  hotelId: string,
  name: string,
): Promise<IntegrationCredentialCreated> {
  return apiFetch<IntegrationCredentialCreated>(
    `/hotels/${hotelId}/integrations/credentials`,
    accessToken,
    { method: "POST", body: JSON.stringify({ name }) },
  );
}

export function revokeIntegrationCredential(
  accessToken: string,
  hotelId: string,
  credentialId: string,
): Promise<IntegrationCredentialSummary> {
  return apiFetch<IntegrationCredentialSummary>(
    `/hotels/${hotelId}/integrations/credentials/${credentialId}/revoke`,
    accessToken,
    { method: "POST" },
  );
}

export function fetchIntegrationStatus(
  accessToken: string,
  hotelId: string,
): Promise<IntegrationStatus> {
  return apiFetch<IntegrationStatus>(
    `/hotels/${hotelId}/integrations/events`,
    accessToken,
  );
}

export function listBookings(
  accessToken: string,
  hotelId: string,
  limit = 15,
  offset = 0,
): Promise<BookingRow[]> {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  return apiFetch<BookingRow[]>(
    `/hotels/${hotelId}/bookings?${query}`,
    accessToken,
  );
}

export function fetchAnalytics(
  accessToken: string,
  hotelId: string,
  startDate: string,
  endDate: string,
): Promise<AnalyticsResponse> {
  const query = new URLSearchParams({
    hotel_id: hotelId,
    start_date: startDate,
    end_date: endDate,
  });
  return apiFetch<AnalyticsResponse>(`/analytics?${query}`, accessToken);
}

export function trainForecast(
  accessToken: string,
  hotelId: string,
): Promise<ForecastModelSummary> {
  return apiFetch<ForecastModelSummary>(
    `/hotels/${hotelId}/forecast/train`,
    accessToken,
    { method: "POST" },
  );
}

export function fetchForecast(
  accessToken: string,
  hotelId: string,
  horizonDays: number,
): Promise<ForecastResponse> {
  const query = new URLSearchParams({ horizon_days: String(horizonDays) });
  return apiFetch<ForecastResponse>(
    `/hotels/${hotelId}/forecast?${query}`,
    accessToken,
  );
}

export function trainCancellationModel(
  accessToken: string,
  hotelId: string,
): Promise<CancellationModelSummary> {
  return apiFetch<CancellationModelSummary>(
    `/hotels/${hotelId}/cancellation/train`,
    accessToken,
    { method: "POST" },
  );
}

export function fetchCancellationRisk(
  accessToken: string,
  hotelId: string,
  riskLevel?: "high" | "medium" | "low",
  limit = 20,
  offset = 0,
): Promise<CancellationResponse> {
  const query = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  if (riskLevel) {
    query.set("risk_level", riskLevel);
  }
  return apiFetch<CancellationResponse>(
    `/hotels/${hotelId}/cancellation?${query}`,
    accessToken,
  );
}

export function fetchPricing(
  accessToken: string,
  hotelId: string,
  horizonDays: number,
): Promise<PricingResponse> {
  const query = new URLSearchParams({ horizon_days: String(horizonDays) });
  return apiFetch<PricingResponse>(
    `/hotels/${hotelId}/pricing?${query}`,
    accessToken,
  );
}

export function generatePricing(
  accessToken: string,
  hotelId: string,
  horizonDays: number,
  constraints: PricingConstraints,
): Promise<PricingResponse> {
  return apiFetch<PricingResponse>(
    `/hotels/${hotelId}/pricing/recommendations`,
    accessToken,
    {
      method: "POST",
      body: JSON.stringify({ horizon_days: horizonDays, constraints }),
    },
  );
}

export function fetchAgentStatus(
  accessToken: string,
  hotelId: string,
): Promise<AgentProviderStatus> {
  return apiFetch<AgentProviderStatus>(`/hotels/${hotelId}/agent/status`, accessToken);
}

export function listAgentConversations(
  accessToken: string,
  hotelId: string,
): Promise<AgentConversationSummary[]> {
  return apiFetch<AgentConversationSummary[]>(
    `/hotels/${hotelId}/agent/conversations`,
    accessToken,
  );
}

export function getAgentConversation(
  accessToken: string,
  hotelId: string,
  conversationId: string,
): Promise<AgentConversationDetail> {
  return apiFetch<AgentConversationDetail>(
    `/hotels/${hotelId}/agent/conversations/${conversationId}`,
    accessToken,
  );
}

export function askAgent(
  accessToken: string,
  hotelId: string,
  message: string,
  conversationId?: string | null,
): Promise<AgentQueryResponse> {
  return apiFetch<AgentQueryResponse>(`/hotels/${hotelId}/agent/query`, accessToken, {
    method: "POST",
    body: JSON.stringify({ message, conversation_id: conversationId ?? null }),
  });
}

export function listAgentApprovals(
  accessToken: string,
  hotelId: string,
  limit = 20,
): Promise<AgentApprovalSummary[]> {
  const query = new URLSearchParams({ limit: String(limit) });
  return apiFetch<AgentApprovalSummary[]>(
    `/hotels/${hotelId}/agent/approvals?${query}`,
    accessToken,
  );
}

export function decideAgentApproval(
  accessToken: string,
  hotelId: string,
  approvalId: string,
  decision: "approved" | "rejected",
): Promise<AgentApprovalSummary> {
  return apiFetch<AgentApprovalSummary>(
    `/hotels/${hotelId}/agent/approvals/${approvalId}/decision`,
    accessToken,
    { method: "POST", body: JSON.stringify({ decision }) },
  );
}
