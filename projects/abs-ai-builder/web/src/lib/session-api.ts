import type { components } from "./generated/api";

export type SessionDetail = components["schemas"]["SessionDetail"];

async function readJson<T>(response: Response): Promise<T> {
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.message || "当前无法访问会话。");
  return payload as T;
}

export async function createSession(): Promise<{ session_id: string }> {
  return readJson(await fetch("/api/v1/sessions", { method: "POST" }));
}

export async function getSession(id: string, signal?: AbortSignal): Promise<SessionDetail> {
  const response = await fetch("/api/v1/sessions/" + encodeURIComponent(id), { cache: "no-store", signal });
  return readJson(response);
}

export async function sendMessage(session: SessionDetail, text: string): Promise<void> {
  const response = await fetch(`/api/v1/sessions/${encodeURIComponent(session.session_id)}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      client_message_id: crypto.randomUUID(), text, base_version: session.active_plan_version,
    }),
  });
  await readJson(response);
}
