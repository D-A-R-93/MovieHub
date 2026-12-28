import { NextResponse } from "next/server";

// Internal liveness route for the frontend container. Public /api/* traffic is
// routed by Nginx to FastAPI, so this endpoint is not part of the public API.
export const dynamic = "force-dynamic";

export function GET(): NextResponse {
  return NextResponse.json(
    { status: "ok" },
    { headers: { "Cache-Control": "no-store" } },
  );
}
