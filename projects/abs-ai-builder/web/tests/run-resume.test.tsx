import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { RunProgress } from "../src/components/run-progress";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const paused = {
  run_id: "r-1", state: "PAUSED", locked_version: 1, mode: "existing_base",
  last_seq: 4, reason: "write_rejected", reconciliation_required: false, steps: [],
  verified_counts: { base: 0, table: 1, field: 1, relation: 0 }, access_links: [],
};

test("resumes the original run after an eligible pause", async () => {
  const fetchRun = vi.fn(async (_url, options) => options?.method === "POST"
    ? Response.json({ run_id: "r-1", state: "QUEUED", resume_result: "accepted" }) : Response.json(paused));
  vi.stubGlobal("fetch", fetchRun);
  render(<RunProgress runId="r-1" />);
  await userEvent.setup().click(await screen.findByRole("button", { name: "继续搭建" }));
  const post = fetchRun.mock.calls.find(([, options]) => options?.method === "POST");
  expect(post?.[0]).toBe("/api/v1/runs/r-1/resume");
  expect(JSON.parse(post?.[1].body).request_id).toMatch(/^[a-f0-9-]{36}$/);
});

test("reuses the resume request ID after losing the response", async () => {
  const retries = vi.fn()
    .mockRejectedValueOnce(new Error("连接中断"))
    .mockResolvedValueOnce(Response.json({ run_id: "r-1", state: "PAUSED", resume_result: "already_requested" }));
  vi.stubGlobal("fetch", vi.fn(async (_url, options) => options?.method === "POST"
    ? retries(options.body) : Response.json({ ...paused, reason: null })));
  render(<RunProgress runId="r-1" />);
  const user = userEvent.setup();
  const button = await screen.findByRole("button", { name: "继续搭建" });
  await user.click(button);
  expect((await screen.findByRole("alert")).textContent).toBe("连接中断");
  await user.click(button);
  expect(retries).toHaveBeenCalledTimes(2);
  expect(retries.mock.calls[1]).toEqual(retries.mock.calls[0]);
});

test("an unknown write with no verified ID cannot be blindly retried", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ ...paused, reconciliation_required: true })));
  render(<RunProgress runId="r-1" />);
  expect(await screen.findByText("需要人工核对。已核验的对象会保留。")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "继续搭建" })).toBeNull();
});
