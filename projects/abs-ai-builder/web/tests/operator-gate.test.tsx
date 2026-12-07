import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { OperatorGate } from "../src/components/operator-gate";
import { getWorkbench, signIn } from "../src/lib/operator-api";

vi.mock("../src/lib/operator-api", () => ({ getWorkbench: vi.fn(), signIn: vi.fn() }));

const health = {
  status: "ok" as const, schema: "ready" as const, operator_configured: true,
  model_configured: false, nocodb_configured: false,
};

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

test("uses the keyboard-accessible gate and presents real configuration states", async () => {
  vi.mocked(getWorkbench).mockResolvedValue({ health, operator: null });
  vi.mocked(signIn).mockResolvedValue({ operator_id: "op_local", expires_at: "2026-11-23T12:00:00Z" });
  const user = userEvent.setup();
  render(<OperatorGate />);

  const input = await screen.findByLabelText("访问口令");
  await user.tab();
  expect(document.activeElement).toBe(input);
  await user.keyboard("test-code{Enter}");
  expect(await screen.findByRole("heading", { name: "应用搭建工作台" })).toBeTruthy();
  expect(signIn).toHaveBeenCalledWith("test-code");
  expect(screen.getByText("NocoDB未就绪")).toBeTruthy();
});

test("shows sign-in errors next to the access code", async () => {
  vi.mocked(getWorkbench).mockResolvedValue({ health, operator: null });
  vi.mocked(signIn).mockRejectedValue(new Error("访问口令不正确。"));
  const user = userEvent.setup();
  render(<OperatorGate />);

  const input = await screen.findByLabelText("访问口令");
  await user.type(input, "wrong");
  await user.click(screen.getByRole("button", { name: "进入工作台" }));
  expect((await screen.findByRole("alert")).textContent).toBe("访问口令不正确。");
  expect(input.getAttribute("aria-invalid")).toBe("true");
});
