import { ApiError } from "@/lib/api/client";

export type ApiFailureKind = "not_found" | "validation" | "invalid_cursor" | "unavailable";

export function classifyApiFailure(error: unknown): ApiFailureKind {
  if (error instanceof ApiError) {
    if (error.status === 404 || error.code === "not_found") {
      return "not_found";
    }
    if (error.status === 422 || error.code === "validation_error") {
      return "validation";
    }
    if (error.code === "invalid_cursor") {
      return "invalid_cursor";
    }
  }
  return "unavailable";
}

export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (failureCount >= 1) {
    return false;
  }
  if (error instanceof ApiError) {
    return error.status === 0 || error.status >= 500;
  }
  return true;
}
