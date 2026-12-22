import type { NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  if (
    !/^(localhost|127\.0\.0\.1)(:\d+)?$/i.test(
      request.headers.get("host") ?? "",
    )
  )
    return new Response("Acesso local apenas.", { status: 403 });
}

// Uploads are capped directly by the route handler, without a middleware body clone.
export const config = { matcher: ["/((?!api/).*)"] };
