import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { WorkbenchShell } from "../src/components/operator-gate";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test("workbench remains usable when external services are unconfigured", () => {
  const network = vi.fn();
  vi.stubGlobal("fetch", network);
  render(<WorkbenchShell health={{
    status: "ok", schema: "ready", operator_configured: true,
    model_configured: false, nocodb_configured: false,
  }} />);
  expect(screen.getByRole("button", { name: "新建对话" })).toBeTruthy();
  expect(screen.getByText("NocoDB未就绪")).toBeTruthy();
  expect(screen.getByText("模型未就绪")).toBeTruthy();
  expect(network).not.toHaveBeenCalled();
});

