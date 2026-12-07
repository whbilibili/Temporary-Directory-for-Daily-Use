import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ConfirmBuild } from "../src/components/confirm-build";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("reads the target first and resubmits the same confirmation after losing the response", async () => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); };
  const transport = vi.fn()
    .mockResolvedValueOnce(Response.json({
      target_key: "target-key", instance: "https://nocodb.test", api_variant: "v3",
      target: { mode: "existing_base", label: "隔离测试 Base" },
    }))
    .mockRejectedValueOnce(new Error("连接中断"))
    .mockResolvedValueOnce(Response.json({ run_id: "r-1", state: "QUEUED", locked_version: 2 }));
  vi.stubGlobal("fetch", transport);
  const onConfirmed = vi.fn();
  const user = userEvent.setup();
  render(<ConfirmBuild sessionId="s-1" version={2} planHash="confirmed-hash" onConfirmed={onConfirmed} />);
  await user.click(screen.getByRole("button", { name: "确认搭建" }));
  expect(await screen.findByText(/隔离测试 Base/)).toBeTruthy();
  expect(transport).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole("button", { name: "确认并提交" }));
  expect((await screen.findByRole("alert")).textContent).toBe("连接中断");
  await user.click(screen.getByRole("button", { name: "确认并提交" }));
  await screen.findByRole("status");
  expect(screen.getByText(/V2 已锁定/)).toBeTruthy();
  expect(transport.mock.calls[1][0]).toBe("/api/v1/sessions/s-1/confirmations");
  expect(JSON.parse(transport.mock.calls[1][1].body)).toEqual({
    version: 2, plan_hash: "confirmed-hash", target_key: "target-key",
  });
  expect(transport.mock.calls[2]).toEqual(transport.mock.calls[1]);
  expect(onConfirmed).toHaveBeenCalledWith({ run_id: "r-1", state: "QUEUED", locked_version: 2 });
});

