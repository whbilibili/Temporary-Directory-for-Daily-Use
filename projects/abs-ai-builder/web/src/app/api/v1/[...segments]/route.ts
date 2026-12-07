import type { NextRequest } from "next/server";

const routes: Record<string, RegExp> = {
  GET: /^(healthz|operator\/session|target\/capabilities|sessions\/[\w-]+(?:\/plans\/\d+)?|runs\/[\w-]+(?:\/(?:events|resources))?)$/,
  POST: /^(operator\/session|sessions(?:\/[\w-]+\/(?:messages|confirmations))?|runs\/[\w-]+\/resume)$/,
};

type RouteContext = { params: Promise<{ segments: string[] }> };

async function proxy(request: NextRequest, { params }: RouteContext): Promise<Response> {
  const { segments } = await params;
  const path = segments.join("/");
  if (segments.some((segment) => segment.includes("/")) || !routes[request.method]?.test(path)) {
    return Response.json({ code: "ROUTE_NOT_FOUND", message: "工作台接口不存在。" }, { status: 404 });
  }

  const headers = new Headers();
  for (const name of ["accept", "content-type", "cookie", "origin", "last-event-id"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  try {
    const upstream = new URL(process.env.ABS_BACKEND_ORIGIN || "http://127.0.0.1:8000");
    upstream.pathname = "/api/v1/" + path;
    upstream.search = request.nextUrl.search;
    const response = await fetch(upstream, {
      method: request.method,
      headers,
      body: request.method === "POST" ? await request.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "error",
      signal: request.signal,
    });
    const outgoing = new Headers({ "Cache-Control": "no-store" });
    const contentType = response.headers.get("content-type");
    if (contentType) outgoing.set("Content-Type", contentType);
    if (contentType?.startsWith("text/event-stream")) outgoing.set("X-Accel-Buffering", "no");
    for (const cookie of response.headers.getSetCookie()) outgoing.append("Set-Cookie", cookie);
    return new Response(response.body, { status: response.status, headers: outgoing });
  } catch {
    return Response.json(
      { code: "BACKEND_UNAVAILABLE", message: "当前无法连接工作台服务。", retryable: true },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
