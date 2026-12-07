import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { TargetStatus } from "../src/components/target-status";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("renders the read evidence without implying write permission", async () => {
  const fetchReport = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      target: { mode: "existing_base", label: "测试 Base" },
      api_variant: "v3",
      capabilities: { state: "readable", server_version: null, sampled_table: true, sampled_fields: 3, reason: null },
    }),
  });
  vi.stubGlobal("fetch", fetchReport);
  const user = userEvent.setup();
  render(<TargetStatus />);
  await user.click(await screen.findByText("NocoDB 可读"));
  expect(screen.getByText("已回读测试表结构，包含 3 个字段。")).toBeTruthy();
  expect(screen.getByText("写入权限待确认后验证。")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "重新探测" }));
  await screen.findByText("NocoDB 可读");
  expect(fetchReport).toHaveBeenCalledTimes(2);
});
