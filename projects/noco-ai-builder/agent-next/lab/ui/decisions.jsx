import { useState } from 'react';
import { AlertTriangle, Check, Send } from 'lucide-react';

function argText(args) {
  if (args == null) return '';
  if (typeof args === 'string') return args;
  return JSON.stringify(args);
}

export function ConfirmationsCard({ confirmations, busy, onConfirm, onCancel }) {
  if (!confirmations?.length) return null;
  return <section className="confirmation-card" aria-label="待确认的删除操作">
    <header><AlertTriangle size={16}/><strong>需要你确认的删除操作</strong></header>
    <ul>{confirmations.map(item =>
      <li key={item.id}><code>{item.name}</code>
        {argText(item.args) && <span className="confirmation-args">{argText(item.args)}</span>}</li>)}</ul>
    <p className="confirmation-note">删除不可恢复。确认后将按上述参数执行；取消则不改动任何资源。</p>
    <div className="actions">
      <button type="button" disabled={busy} onClick={onCancel}>取消</button>
      <button type="button" className="danger" disabled={busy} onClick={onConfirm}>{busy ? '处理中' : '确认执行'}</button>
    </div>
  </section>;
}

function QuestionField({ question, value, onChange }) {
  const { key, question: text, kind, options = [], why } = question;
  const isText = kind === 'text';
  const selected = new Set(String(value ?? '').split(/[、,，]/).map(item => item.trim()).filter(Boolean));
  function pick(option) {
    if (kind === 'multi') {
      const next = new Set(selected);
      next.has(option) ? next.delete(option) : next.add(option);
      onChange([...next].join('、'));
    } else {
      onChange(selected.has(option) ? '' : option);
    }
  }
  return <div className="clarify-question">
    <div className="clarify-q-head"><strong>{text}</strong>{why && <small>{why}</small>}</div>
    {!isText && <div className="clarify-options">{options.map(option => {
      const active = selected.has(option);
      return <button type="button" key={option} className={active ? 'active' : ''}
        onClick={() => pick(option)}><Check size={13}/>{option}</button>;
    })}</div>}
    <input className="clarify-free" type="text" placeholder={isText ? '输入你的回答' : '选择上方选项，或自由编辑答案'}
      value={value ?? ''} onChange={event => onChange(event.target.value)}/>
  </div>;
}

export function ClarificationCard({ item, busy, onAnswer, onSkip }) {
  const [answers, setAnswers] = useState(() => Object.fromEntries(
    (item?.questions ?? []).map(q => [q.key, q.kind !== 'text' ? (q.options?.[0] ?? '') : ''])));
  if (!item?.questions?.length) return null;
  const missing = item.questions.some(q => !String(answers[q.key] ?? '').trim());
  function submit() {
    const text = ['以下是我对澄清问题的回答：',
      ...item.questions.map(q => `- 「${q.question}」：${answers[q.key] ?? ''}`)].join('\n');
    onAnswer(text);
  }
  return <section className="clarification-card" aria-label="需求澄清">
    <header><strong>需要你补充几点信息</strong>{item.summary && <small>{item.summary}</small>}</header>
    {item.questions.map(q => <QuestionField key={q.key} question={q} value={answers[q.key] ?? ''}
      onChange={value => setAnswers(current => ({ ...current, [q.key]: value }))}/>)}
    <p className="clarify-note">选项只是参考，可以自由编辑；也可以让 AI 自行决定并继续。</p>
    <div className="actions">
      <button type="button" disabled={busy} onClick={onSkip}>让 AI 自行决定</button>
      <button type="button" className="primary" disabled={busy || missing} onClick={submit}>
        <Send size={14}/>{busy ? '提交中' : '提交回答'}</button>
    </div>
  </section>;
}
