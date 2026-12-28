import type { z } from "zod";

import {
  apiErrorEnvelopeSchema,
  type ApiErrorDetail,
} from "@/lib/api/schemas";

export type QueryParams = Record<string, string | number | boolean | null | undefined>;

export type ApiFetchOptions<T> = {
  path: string;
  params?: QueryParams;
  schema: z.ZodType<T>;
  signal?: AbortSignal;
};

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: readonly ApiErrorDetail[];

  constructor({
    status,
    code,
    message,
    requestId = null,
    details = [],
  }: {
    status: number;
    code: string;
    message: string;
    requestId?: string | null;
    details?: readonly ApiErrorDetail[];
  }) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

export function buildApiUrl(path: string, params?: QueryParams): string {
  const searchParams = new URLSearchParams();

  for (const [key, value] of Object.entries(params ?? {})) {
    if (value === null || value === undefined) {
      continue;
    }
    const serialized = String(value);
    if (serialized === "") {
      continue;
    }
    searchParams.set(key, serialized);
  }

  const query = searchParams.toString();
  return `/api/v1${path}${query ? `?${query}` : ""}`;
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

export async function apiFetch<T>({
  path,
  params,
  schema,
  signal,
}: ApiFetchOptions<T>): Promise<T> {
  let response: Response;

  try {
    response = await fetch(buildApiUrl(path, params), {
      headers: { Accept: "application/json" },
      signal,
    });
  } catch (error) {
    if (signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) {
      throw error;
    }
    throw new ApiError({
      status: 0,
      code: "network_error",
      message: "The catalog service could not be reached.",
    });
  }

  const body = await readJson(response);

  if (!response.ok) {
    const parsedError = apiErrorEnvelopeSchema.safeParse(body);
    if (parsedError.success) {
      throw new ApiError({
        status: response.status,
        code: parsedError.data.error.code,
        message: parsedError.data.error.message,
        requestId: parsedError.data.error.request_id ?? null,
        details: parsedError.data.error.details ?? [],
      });
    }
    throw new ApiError({
      status: response.status,
      code: "http_error",
      message: "The catalog service returned an unexpected error.",
    });
  }

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    throw new ApiError({
      status: response.status,
      code: "invalid_response",
      message: "The catalog service returned an unexpected payload.",
    });
  }

  return parsed.data;
}
