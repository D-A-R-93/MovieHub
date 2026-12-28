import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/client";
import { classifyApiFailure, shouldRetryQuery } from "@/lib/api/errors";

describe("classifyApiFailure", () => {
  it("classifies 404 and not_found envelopes", () => {
    expect(
      classifyApiFailure(new ApiError({ status: 404, code: "not_found", message: "x" })),
    ).toBe("not_found");
    expect(
      classifyApiFailure(new ApiError({ status: 400, code: "not_found", message: "x" })),
    ).toBe("not_found");
  });

  it("classifies validation errors and invalid cursors", () => {
    expect(
      classifyApiFailure(
        new ApiError({ status: 422, code: "validation_error", message: "x" }),
      ),
    ).toBe("validation");
    expect(
      classifyApiFailure(new ApiError({ status: 400, code: "invalid_cursor", message: "x" })),
    ).toBe("invalid_cursor");
  });

  it("treats unknown failures as unavailable", () => {
    expect(classifyApiFailure(new Error("boom"))).toBe("unavailable");
    expect(
      classifyApiFailure(new ApiError({ status: 503, code: "unavailable", message: "x" })),
    ).toBe("unavailable");
  });
});

describe("shouldRetryQuery", () => {
  it("retries transient failures at most once", () => {
    expect(shouldRetryQuery(0, new ApiError({ status: 0, code: "network_error", message: "x" }))).toBe(true);
    expect(shouldRetryQuery(0, new ApiError({ status: 503, code: "unavailable", message: "x" }))).toBe(true);
    expect(shouldRetryQuery(1, new ApiError({ status: 503, code: "unavailable", message: "x" }))).toBe(false);
  });

  it("does not retry client errors", () => {
    expect(shouldRetryQuery(0, new ApiError({ status: 404, code: "not_found", message: "x" }))).toBe(false);
    expect(shouldRetryQuery(0, new ApiError({ status: 422, code: "validation_error", message: "x" }))).toBe(false);
  });
});
