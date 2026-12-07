"use client";

import { MessageSquarePlus } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { createSession, getSession, sendMessage, type SessionDetail } from "../lib/session-api";

export function ConversationPanel({ active, modelConfigured = false, onSessionChange }: {
  active: boolean;
  modelConfigured?: boolean;
  onSessionChange?: (session: SessionDetail) => void;
}) {
  const [session, setSession] = useState<SessionDetail | null>(null);
  const [pending, setPending] = useState(false);
  const [sending, setSending] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const id = new URL(window.location.href).searchParams.get("session");
    if (id) {
      getSession(id, controller.signal).then((loaded) => {
        if (controller.signal.aborted) return;
        setSession(loaded);
        onSessionChange?.(loaded);
      }).catch((problem: unknown) => {
        if (!controller.signal.aborted) {
          setError(problem instanceof Error ? problem.message : "无法恢复会话。");
        }
      });
    }
    return () => controller.abort();
  }, [onSessionChange]);

  async function newConversation() {
    setPending(true);
    setError("");
    try {
      const { session_id } = await createSession();
      const next = await getSession(session_id);
      const url = new URL(window.location.href);
      url.searchParams.set("session", session_id);
      window.history.replaceState(null, "", url);
      setSession(next);
      onSessionChange?.(next);
      setDraft("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "无法创建会话。");
    } finally {
      setPending(false);
    }
  }

  async function submitMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || sending || !draft.trim()) return;
    setSending(true);
    setError("");
    try {
      await sendMessage(session, draft.trim());
      const refreshed = await getSession(session.session_id);
      setSession(refreshed);
      onSessionChange?.(refreshed);
      setDraft("");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "规划未完成。");
    } finally {
      setSending(false);
    }
  }

  return (
    <section className={`panel conversation-panel ${active ? "pane-active" : "pane-inactive"}`} aria-labelledby="chat-title">
      <header className="pane-heading">
        <h2 id="chat-title">对话</h2>
        <button type="button" className="secondary-button inline-button" onClick={newConversation} disabled={pending || sending}>
          <MessageSquarePlus size={17} aria-hidden /> {pending ? "正在创建…" : "新建对话"}
        </button>
      </header>
      {error && <p role="alert" className="error-text">{error}</p>}
      {session ? (
        <>
          {session.messages.length > 0 ? (
            <ol className="message-list" aria-label="会话消息">
              {session.messages.map((message) => (
                <li className="message" key={message.id}>
                  <span>{message.role === "user" ? "你" : "助手"}{message.status === "failed" && " · 未完成"}</span>
                  <p>{message.content}</p>
                </li>
              ))}
            </ol>
          ) : <p className="pane-empty">会话已创建，暂无消息。</p>}
          {modelConfigured ? <form className="message-compose" onSubmit={submitMessage}>
            <label htmlFor="message-draft">业务需求</label>
            <textarea id="message-draft" rows={3} maxLength={8000} value={draft} onChange={(event) => setDraft(event.target.value)} />
            <button className="primary-button" disabled={sending || !draft.trim()}>{sending ? "正在规划…" : "发送"}</button>
          </form> : <p className="pane-empty">配置模型后可发送需求。</p>}
        </>
      ) : <p className="pane-empty">新建对话以开始规划应用。</p>}
    </section>
  );
}
