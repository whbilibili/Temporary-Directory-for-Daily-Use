import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PlanPreview } from "../src/components/plan-preview";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders the persisted plan version and relationship directions", async () => {
  const transport = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      plan: {
        app: { name: "客户管理", description: "保存客户和跟进记录" },
        version: 1,
        tables: [
          { ref: "customer", name: "客户", description: "基础表", fields: [{ ref: "customer_name", name: "姓名", type: "short_text", config: {} }] },
          { ref: "followup", name: "跟进", description: "明细表", fields: [{ ref: "followup_notes", name: "备注", type: "long_text", config: {} }] },
        ],
        relations: [{ ref: "followup_customer", name: "联系客户", source_table_ref: "followup", target_table_ref: "customer" }],
      },
    }),
  });
  vi.stubGlobal("fetch", transport);
  render(<PlanPreview active sessionId="test-session" version={1} />);
  expect(await screen.findByText("客户管理")).toBeTruthy();
  expect(screen.getByText("跟进 → 客户（联系客户，多对一）")).toBeTruthy();
  expect(screen.getByText("V1")).toBeTruthy();
  expect(transport.mock.calls[0][0]).toBe("/api/v1/sessions/test-session/plans/1");
});
