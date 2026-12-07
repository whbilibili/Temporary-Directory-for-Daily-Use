import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { PlanPreview } from "../src/components/plan-preview";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows revision history, added fields and Markdown for the selected version", async () => {
  vi.stubGlobal("fetch", vi.fn(async (path: string) => {
    if (path.endsWith("?view=markdown")) return new Response("# 客户应用\n方案版本 V1");
    const version = path.endsWith("/2") ? 2 : 1;
    return Response.json({
      plan: { version, app: { name: "客户应用", description: "客户管理" }, tables: [], relations: [] },
      diff: version === 2 ? {
        base_version: 1,
        changes: [{ operation: "add", kind: "field", ref: "customer_source", reason: "direct", before: null, after: { name: "客户来源" } }],
      } : null,
    });
  }));
  const user = userEvent.setup();
  render(<PlanPreview active sessionId="session" version={2} versions={[{ version: 2 }, { version: 1 }]} />);
  await user.click(await screen.findByText("与 V1 的差异"));
  expect(screen.getByText(/新增\s*客户来源/)).toBeTruthy();
  await user.selectOptions(screen.getByRole("combobox", { name: "方案版本" }), "1");
  const markdown = await screen.findByText("Markdown 预览");
  await user.click(markdown);
  expect(await screen.findByText(/方案版本 V1/)).toBeTruthy();
});
