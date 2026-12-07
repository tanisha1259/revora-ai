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
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${accessToken}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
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
    throw new ApiError(message, code, response.status);
  }

  return (await response.json()) as T;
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
