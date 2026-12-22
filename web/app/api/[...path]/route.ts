import type { NextRequest } from "next/server";

function error(status: number, code: string, message: string) {
  return Response.json({ detail: { code, message } }, { status });
}

async function forward(request: NextRequest) {
  const host = request.headers.get("host") ?? "";
  const origin = request.headers.get("origin");
  if (
    !/^(localhost|127\.0\.0\.1)(:\d+)?$/i.test(host) ||
    (origin && origin !== "http://" + host)
  ) {
    return error(403, "LOCAL_ONLY", "Use a origem local da aplicação.");
  }
  const { pathname, search } = request.nextUrl;
  if (!/^\/api\/lotes(\/[a-z0-9_-]+)*$/.test(pathname))
    return error(404, "NOT_FOUND", "Rota não encontrada.");

  const limit = pathname === "/api/lotes" ? 3 * 1024 ** 2 + 65536 : 16384;
  const oversized = () =>
    error(413, "REQUEST_SIZE", "A requisição excede o limite permitido.");
  if (Number(request.headers.get("content-length")) > limit) return oversized();
  const chunks: Uint8Array<ArrayBuffer>[] = [];
  const reader = request.body?.getReader();
  let size = 0;
  if (reader) {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        await reader.cancel();
        return oversized();
      }
      chunks.push(new Uint8Array(value));
    }
  }
  try {
    const base = process.env.API_URL ?? "http://127.0.0.1:8000";
    const upstream = await fetch(base + pathname + search, {
      method: request.method,
      headers: { "content-type": request.headers.get("content-type") ?? "" },
      body: reader ? new Blob(chunks) : undefined,
      cache: "no-store",
      redirect: "error",
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "content-type": "application/json",
        "cache-control": "no-store",
      },
    });
  } catch {
    return error(502, "UNAVAILABLE", "API indisponível. Tente novamente.");
  }
}

export { forward as GET, forward as POST };
