import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  deriveReadinessView,
  ReadinessPanel,
} from "@/components/readiness-panel";
import en from "@/messages/en.json";

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  const result = render(
    <QueryClientProvider client={queryClient}>
      <ReadinessPanel labels={en.status} components={en.components} />
    </QueryClientProvider>,
  );

  return { ...result, queryClient };
}

function jsonResponse(status: number, body: unknown): Response {
  return {
    status,
    json: async () => body,
  } as unknown as Response;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("deriveReadinessView", () => {
  it("reports checking while pending, even without data", () => {
    expect(
      deriveReadinessView({ isPending: true, isError: false, data: undefined }),
    ).toEqual({ state: "checking", checks: {} });
  });

  it("reports unreachable when the request failed", () => {
    expect(
      deriveReadinessView({
        isPending: false,
        isError: true,
        data: {
          httpStatus: 200,
          payload: { status: "ready", checks: { database: "ok", redis: "ok" } },
        },
      }),
    ).toEqual({ state: "unreachable", checks: {} });
  });

  it("reports degraded unless status is ready with HTTP 200", () => {
    expect(
      deriveReadinessView({
        isPending: false,
        isError: false,
        data: {
          httpStatus: 503,
          payload: { status: "ready", checks: { database: "ok", redis: "ok" } },
        },
      }),
    ).toEqual({
      state: "degraded",
      checks: { database: "ok", redis: "ok" },
    });

    expect(
      deriveReadinessView({
        isPending: false,
        isError: false,
        data: {
          httpStatus: 200,
          payload: { status: "not_ready", checks: { database: "ok", redis: "ok" } },
        },
      }),
    ).toEqual({
      state: "degraded",
      checks: { database: "ok", redis: "ok" },
    });
  });
});

describe("ReadinessPanel", () => {
  it("shows the live ready state with per-component checks", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      jsonResponse(200, {
        status: "ready",
        checks: { database: "ok", redis: "ok" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const { queryClient } = renderPanel();

    expect(screen.getByTestId("readiness-state")).toHaveAttribute(
      "data-state",
      "checking",
    );

    expect(await screen.findByText("All services are ready")).toBeInTheDocument();
    expect(screen.getByTestId("readiness-state")).toHaveAttribute("data-state", "ready");
    expect(screen.getByTestId("check-database")).toHaveAttribute("data-state", "ok");
    expect(screen.getByTestId("check-redis")).toHaveAttribute("data-state", "ok");
    expect(fetchMock).toHaveBeenCalledWith(
      "/health/ready",
      expect.objectContaining({ cache: "no-store" }),
    );

    queryClient.clear();
  });

  it("shows a degraded state when the readiness endpoint returns 503", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(503, {
          status: "not_ready",
          checks: { database: "unavailable", redis: "ok" },
        }),
      ),
    );

    const { queryClient } = renderPanel();

    expect(
      await screen.findByText("Some services are unavailable"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("readiness-state")).toHaveAttribute("data-state", "degraded");
    expect(screen.getByTestId("check-database")).toHaveAttribute(
      "data-state",
      "unavailable",
    );
    expect(screen.getByTestId("check-database")).toHaveTextContent("Unavailable");
    expect(screen.getByTestId("check-redis")).toHaveAttribute("data-state", "ok");

    queryClient.clear();
  });

  it("does not claim readiness when the request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network down")));

    const { queryClient } = renderPanel();

    expect(
      await screen.findByText("The service could not be reached"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("readiness-state")).toHaveAttribute(
      "data-state",
      "unreachable",
    );
    expect(screen.getByTestId("check-database")).toHaveAttribute("data-state", "unknown");
    expect(screen.getByTestId("check-redis")).toHaveAttribute("data-state", "unknown");

    queryClient.clear();
  });

  it("rejects an unexpected payload instead of trusting it", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(200, { status: "weird" })));

    const { queryClient } = renderPanel();

    expect(
      await screen.findByText("The service could not be reached"),
    ).toBeInTheDocument();
    expect(screen.getByTestId("readiness-state")).toHaveAttribute(
      "data-state",
      "unreachable",
    );

    queryClient.clear();
  });

  it("recovers after a manual retry", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("network down"))
      .mockResolvedValueOnce(
        jsonResponse(200, { status: "ready", checks: { database: "ok", redis: "ok" } }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const user = userEvent.setup();
    const { queryClient } = renderPanel();

    expect(
      await screen.findByText("The service could not be reached"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Check again" }));

    expect(await screen.findByText("All services are ready")).toBeInTheDocument();
    expect(screen.getByTestId("readiness-state")).toHaveAttribute("data-state", "ready");
    expect(fetchMock).toHaveBeenCalledTimes(2);

    queryClient.clear();
  });
});
