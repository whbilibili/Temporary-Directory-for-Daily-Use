import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ConversationPanel } from "../src/components/conversation-panel";
import { createSession, getSession } from "../src/lib/session-api";

vi.mock("../src/lib/session-api", () => ({ createSession: vi.fn(), getSession: vi.fn() }));

const session = {
  session_id: "session-123", messages: [], plan_versions: [], active_plan_version: null, run_id: null,
};

afterEach(() => {
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.resetAllMocks();
});

test("creates a session and keeps it in the workbench URL", async () => {
  vi.mocked(createSession).mockResolvedValue({ session_id: session.session_id });
  vi.mocked(getSession).mockResolvedValue(session);
  const user = userEvent.setup();
  render(<ConversationPanel active />);
  await user.click(screen.getByRole("button", { name: "新建对话" }));
  expect(await screen.findByText("会话已创建，暂无消息。")).toBeTruthy();
  expect(new URL(window.location.href).searchParams.get("session")).toEqual(session.session_id);
});

test("restores server-side timeline after a reload", async () => {
  window.history.replaceState(null, "", "/?session=session-123");
  vi.mocked(getSession).mockResolvedValue({
    ...session,
    messages: [{ id: "message-1", role: "user", status: "delivered", content: "客户管理", created_at: "2026-11-23" }],
  });
  render(<ConversationPanel active />);
  expect(await screen.findByText("客户管理")).toBeTruthy();
  expect(createSession).not.toHaveBeenCalled();
});
