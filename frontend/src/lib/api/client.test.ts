import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

import { ApiError, apiFetch, buildApiUrl } from "@/lib/api/client";

const payloadSchema = z.object({ value: z.string() });

afterEach(() => {
  vi.unstubAllGlobals();
});

function response(status: number, body: unknown): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as unknown as Response;
}

describe("buildApiUrl", () => {
  it("prefixes the API base and serializes defined, non-empty parameters", () => {
    expect(
      buildApiUrl("/search", {
        q: "matrix",
        locale: "fa",
        cursor: null,
        kind: undefined,
        genre: "",
        min_rating: 7.5,
      }),
    ).toBe("/api/v1/search?q=matrix&locale=fa&min_rating=7.5");
  });

  it("omits the query string when nothing is set", () => {
    expect(buildApiUrl("/titles")).toBe("/api/v1/titles");
    expect(buildApiUrl("/titles", { cursor: null })).toBe("/api/v1/titles");
  });
});

describe("apiFetch", () => {
  it("requests the built URL with an Accept header and validates the payload", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(response(200, { value: "ok" }));
    vi.stubGlobal("fetch", fetchMock);

    const result = await apiFetch({
      path: "/titles",
      params: { locale: "en" },
      schema: payloadSchema,
    });

    expect(result).toEqual({ value: "ok" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/titles?locale=en",
      expect.objectContaining({
        headers: { Accept: "application/json" },
      }),
    );
  });

  it("surfaces the server error envelope as an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        response(404, {
          error: {
            code: "not_found",
            message: "Title not found.",
            request_id: "req-1",
            details: [{ location: "path", message: "missing", type: "not_found" }],
          },
        }),
      ),
    );

    const error = await apiFetch({
      path: "/titles/missing",
      schema: payloadSchema,
    }).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 404,
      code: "not_found",
      message: "Title not found.",
      requestId: "req-1",
      details: [{ location: "path", message: "missing", type: "not_found" }],
    });
  });

  it("falls back when an error response does not match the envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response(502, "bad gateway")));

    const error = await apiFetch({ path: "/titles", schema: payloadSchema }).catch(
      (caught: unknown) => caught,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 502, code: "http_error" });
  });

  it("rejects payloads that do not match the schema", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response(200, { value: 1 })));

    const error = await apiFetch({ path: "/titles", schema: payloadSchema }).catch(
      (caught: unknown) => caught,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 200, code: "invalid_response" });
  });

  it("maps network failures to an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));

    const error = await apiFetch({ path: "/titles", schema: payloadSchema }).catch(
      (caught: unknown) => caught,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 0, code: "network_error" });
  });

  it("rethrows aborts so task cancellation is preserved", async () => {
    const abortError = new DOMException("Aborted", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abortError));

    await expect(
      apiFetch({ path: "/titles", schema: payloadSchema }),
    ).rejects.toBe(abortError);
  });
});
