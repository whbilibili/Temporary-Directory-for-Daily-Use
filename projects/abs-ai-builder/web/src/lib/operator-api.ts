import type { components } from "./generated/api";

export type Health = components["schemas"]["Health"];
export type Operator = components["schemas"]["OperatorSession"];

type Bootstrap = { health: Health; operator: Operator | null };

export async function getWorkbench(): Promise<Bootstrap> {
  const response = await fetch("/api/v1/healthz", { cache: "no-store" });
  const health = (await response.json()) as Health;
  if (typeof health.operator_configured !== "boolean") {
    throw new Error("当前无法连接工作台服务。");
  }
  if (!health.operator_configured || health.schema !== "ready") {
    return { health, operator: null };
  }

  const session = await fetch("/api/v1/operator/session", { cache: "no-store" });
  if (session.status === 401) return { health, operator: null };
  if (!session.ok) throw new Error("无法读取操作员会话，请重新加载。");
  return { health, operator: (await session.json()) as Operator };
}

export async function signIn(accessCode: string): Promise<Operator> {
  const response = await fetch("/api/v1/operator/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ access_code: accessCode }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.message ?? "无法验证访问口令。");
  return payload as Operator;
}
