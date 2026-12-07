import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { RunProgress } from "../src/components/run-progress";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test("displays the verified resource counts and links from the final run snapshot", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({
    run_id: "r-1", state: "COMPLETED", locked_version: 1, mode: "existing_base",
    last_seq: 14, reason: null, reconciliation_required: false,
    steps: [{ step_key: "verify", phase: "verify", resource_ref: "@plan", status: "VERIFIED", reason: null }],
    verified_counts: { base: 0, table: 3, field: 9, relation: 2 },
    access_links: [{ label: "客户", url: "https://nocodb.test/w_x/p_x/m_x" }],
  })));
  render(<RunProgress runId="r-1" />);
  expect(await screen.findByText("V1 · 已完成")).toBeTruthy();
  expect(screen.getByText(/已核验 3 张表、9 个字段、2 条关联/)).toBeTruthy();
  expect(screen.getByRole("link", { name: /客户/ }).getAttribute("href")).toBe("https://nocodb.test/w_x/p_x/m_x");
});

test("shows the original target and loads verified IDs only when the operator opens the record", async () => {
  const transport = vi.fn(async (url: string) => url.endsWith("/resources")
    ? Response.json([{ kind: "table", logical_ref: "customers", label: "客户", platform_id: "m_customers", derived: false }])
    : Response.json({
      run_id: "r-2", state: "PAUSED", locked_version: 1, mode: "existing_base", last_seq: 5,
      target: { label: "客户测试 Base", instance: "https://nocodb.test", scope_hint: "…p_test" },
      failure_receipt: { step_key: "table:followups", status: 403, request_id: "req-2" },
      reason: "write_rejected", reconciliation_required: false, steps: [], access_links: [],
      verified_counts: { base: 0, table: 1, field: 0, relation: 0 },
    }));
  vi.stubGlobal("fetch", transport);
  render(<RunProgress runId="r-2" />);
  expect(await screen.findByText(/客户测试 Base.*nocodb.test/)).toBeTruthy();
  expect(screen.getByText(/HTTP 403.*req-2/)).toBeTruthy();
  expect(transport).toHaveBeenCalledTimes(1);
  await userEvent.setup().click(screen.getByText("运行记录与已核验资源"));
  expect(await screen.findByText("m_customers")).toBeTruthy();
  expect(transport.mock.calls[1][0]).toBe("/api/v1/runs/r-2/resources");
});

test("retries reading the final snapshot after a stream closes during a connection failure", async () => {
  const baseline = {
    run_id: "r-stream", state: "QUEUED", locked_version: 1, mode: "existing_base", last_seq: 1,
    reason: null, reconciliation_required: false, steps: [], access_links: [],
    verified_counts: { base: 0, table: 0, field: 0, relation: 0 },
  };
  const transport = vi.fn()
    .mockResolvedValueOnce(Response.json(baseline))
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ ...baseline, state: "COMPLETED", last_seq: 3 }));
  class Stream extends EventTarget {
    static active: Stream;
    constructor(readonly url: string) { super(); Stream.active = this; }
    close() {}
  }
  vi.stubGlobal("fetch", transport);
  vi.stubGlobal("EventSource", Stream);
  render(<RunProgress runId="r-stream" />);
  await screen.findByText("V1 · 等待执行");
  expect(Stream.active.url).toContain("after_seq=1");
  Stream.active.dispatchEvent(new Event("close"));
  expect(await screen.findByText("进度连接中断，正在重试…")).toBeTruthy();
  expect(await screen.findByText("V1 · 已完成", {}, { timeout: 2500 })).toBeTruthy();
  expect(transport).toHaveBeenCalledTimes(3);
});

