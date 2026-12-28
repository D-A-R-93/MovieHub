"use client";

import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import type { Messages } from "@/i18n/config";
import { cn } from "@/lib/utils";

const checkStateSchema = z.enum(["ok", "unavailable"]);
const readinessSchema = z.object({
  status: z.enum(["ready", "not_ready"]),
  checks: z.record(z.string(), checkStateSchema),
});

type CheckState = z.infer<typeof checkStateSchema>;
type ReadinessPayload = z.infer<typeof readinessSchema>;

export type ReadinessResponseData = {
  httpStatus: number;
  payload: ReadinessPayload;
};

export type ReadinessViewState = "checking" | "ready" | "degraded" | "unreachable";

export type ReadinessView = {
  state: ReadinessViewState;
  checks: Readonly<Record<string, CheckState>>;
};

const COMPONENT_KEYS = ["database", "redis"] as const;

const stateStyles: Record<ReadinessViewState, string> = {
  checking: "border-sky-400/20 bg-sky-400/[0.06] text-sky-200",
  ready: "border-emerald-400/25 bg-emerald-400/[0.07] text-emerald-200",
  degraded: "border-amber-400/25 bg-amber-400/[0.07] text-amber-200",
  unreachable: "border-rose-400/25 bg-rose-400/[0.07] text-rose-200",
};

const checkStyles: Record<CheckState | "unknown", string> = {
  ok: "text-emerald-300",
  unavailable: "text-amber-300",
  unknown: "text-muted-foreground",
};

async function fetchReadiness(signal: AbortSignal): Promise<ReadinessResponseData> {
  const response = await fetch("/health/ready", {
    cache: "no-store",
    headers: { Accept: "application/json" },
    signal,
  });

  let body: unknown;
  try {
    body = await response.json();
  } catch {
    body = null;
  }

  const parsed = readinessSchema.safeParse(body);
  if (!parsed.success) {
    throw new Error("The readiness endpoint returned an unexpected payload.");
  }

  return { httpStatus: response.status, payload: parsed.data };
}

export function deriveReadinessView({
  isPending,
  isError,
  data,
}: {
  isPending: boolean;
  isError: boolean;
  data: ReadinessResponseData | undefined;
}): ReadinessView {
  if (isPending) {
    return { state: "checking", checks: {} };
  }
  if (isError || !data) {
    return { state: "unreachable", checks: {} };
  }

  const isReady = data.httpStatus === 200 && data.payload.status === "ready";
  return {
    state: isReady ? "ready" : "degraded",
    checks: data.payload.checks,
  };
}

type ReadinessPanelProps = {
  labels: Messages["status"];
  components: Messages["components"];
};

export function ReadinessPanel({ labels, components }: ReadinessPanelProps) {
  const readinessQuery = useQuery({
    queryKey: ["system", "readiness"],
    queryFn: ({ signal }) => fetchReadiness(signal),
    retry: false,
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: false,
  });

  const view = deriveReadinessView({
    isPending: readinessQuery.isPending,
    isError: readinessQuery.isError,
    data: readinessQuery.data,
  });

  return (
    <section
      aria-labelledby="readiness-title"
      className="relative overflow-hidden rounded-3xl border border-white/10 bg-card/80 p-5 shadow-2xl shadow-black/30 backdrop-blur sm:p-6"
    >
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -end-16 -top-24 size-48 rounded-full bg-primary/10 blur-3xl"
      />
      <div className="relative flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 id="readiness-title" className="text-base font-semibold text-foreground">
            {labels.title}
          </h2>
          <p className="mt-1.5 max-w-sm text-sm leading-6 text-muted-foreground">
            {labels.description}
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start border-white/12 bg-white/[0.03] text-foreground hover:bg-white/[0.07]"
          onClick={() => void readinessQuery.refetch()}
          disabled={readinessQuery.isFetching}
        >
          <RefreshCw
            aria-hidden="true"
            className={cn("size-3.5", readinessQuery.isFetching && "animate-spin")}
          />
          {readinessQuery.isFetching ? labels.refreshing : labels.retry}
        </Button>
      </div>

      <div
        data-testid="readiness-state"
        data-state={view.state}
        role="status"
        aria-live="polite"
        className={cn(
          "relative mt-6 flex items-center gap-3 rounded-2xl border px-4 py-3 text-sm font-medium",
          stateStyles[view.state],
        )}
      >
        <span aria-hidden="true" className="size-2 rounded-full bg-current" />
        <span>{labels[view.state]}</span>
      </div>

      <dl className="relative mt-4 grid gap-3 sm:grid-cols-2">
        {COMPONENT_KEYS.map((key) => {
          const checkState = view.checks[key] ?? "unknown";
          const checkLabel =
            checkState === "ok"
              ? labels.ok
              : checkState === "unavailable"
                ? labels.unavailable
                : labels.unknown;

          return (
            <div
              key={key}
              className="flex items-center justify-between gap-3 rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3"
            >
              <dt className="text-sm text-foreground/80">{components[key]}</dt>
              <dd
                data-testid={`check-${key}`}
                data-state={checkState}
                className={cn("text-xs font-medium", checkStyles[checkState])}
              >
                {checkLabel}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}
