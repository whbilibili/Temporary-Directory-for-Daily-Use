import fs from 'node:fs';
import path from 'node:path';
import { marked } from '/Users/wanghong/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/marked/lib/marked.esm.js';

const root = path.dirname(new URL(import.meta.url).pathname);
const stem = '2026-10-01-claude-code源码深度解析';
const md = fs.readFileSync(path.join(root, stem + '.md'), 'utf8');
const tokens = marked.lexer(md);
fs.writeFileSync(path.join(root, 'reader-tokens.json'), JSON.stringify(tokens));
let content = marked.parse(md);
let n = 0;
const headings = [];
content = content.replace(/<h([23])>(.*?)<\/h\1>/g, (_, level, title) => {
  const id = 'section-' + (++n);
  headings.push({ level, title, id });
  return `<h${level} id="${id}">${title}</h${level}>`;
});
const bibliography = content.indexOf('>Bibliography｜');
const split = content.lastIndexOf('<h2', bibliography);
let main = content.slice(0, split);
let bib = content.slice(split);
main = main.replace(/\[(\d+)\]/g, '<sup><a href="#source-$1" aria-label="来源 $1">[$1]</a></sup>');
bib = bib.replace(/<p>\[(\d+)\]/g, '<p id="source-$1">[$1]');
content = main + bib;
const nav = headings.map(h => `<a class="level-${h.level}" href="#${h.id}">${h.title}</a>`).join('');
const diagram = `<section class="demo" aria-label="主循环教学演示">
<div class="eyebrow">纸上实验 · 点击走一轮</div><h2>一句“修好登录”，电脑里发生了什么？</h2>
<p>下面是原创教学模拟，不会读取文件、执行命令或调用模型。</p>
<div class="stages"><span>收集资料</span><b>→</b><span>模型提议</span><b>→</b><span>授权与执行</span><b>→</b><span>结果回传</span></div>
<div id="step-title" role="status" aria-live="polite"></div><p id="step-body"></p><pre id="step-record"></pre>
<button id="next">下一步</button><button id="restart">从头看</button><small id="step-counter"></small></section>`;
const css = `:root{--ink:#183444;--navy:#003d5c;--paper:#fff;--muted:#617682;--line:#dbe4e9}*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f5f7f9;color:var(--ink);font:16px/1.9 -apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif}a{color:#00678d;text-underline-offset:3px}aside{position:fixed;left:0;top:0;bottom:0;width:265px;overflow:auto;padding:28px 20px;background:#eef3f6;border-right:1px solid var(--line)}aside strong{display:block;font-size:20px;margin-bottom:20px}aside a{display:block;text-decoration:none;line-height:1.55;font-size:13px;padding:6px 0}.level-3{padding-left:12px;color:#647780}main{max-width:1080px;margin-left:265px;padding:40px 55px 80px;background:var(--paper)}h1{font-size:36px;line-height:1.45;letter-spacing:-1px;margin:24px 0}h2{font-size:25px;margin:55px 0 18px;border-top:1px solid var(--line);padding-top:24px;scroll-margin-top:20px}h3{font-size:21px;margin:35px 0 15px;scroll-margin-top:20px}p{margin:16px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:20px;background:#f0f4f6;border-left:3px solid #7da2b7;line-height:1.65;font-size:13px;font-family:ui-monospace,SFMono-Regular,'PingFang SC',monospace}code{font-size:.88em;background:#eef3f6;padding:2px 4px}pre code{padding:0;background:none}table{width:100%;border-collapse:collapse;margin:25px 0;font-size:14px;line-height:1.75}th,td{padding:12px;border:1px solid var(--line);text-align:left;vertical-align:top}th{background:#edf3f6}sup a{text-decoration:none;font-size:11px}.eyebrow{color:var(--muted);font-size:12px;letter-spacing:1px}.demo{border:1px solid var(--line);background:#f8fafb;padding:24px;margin:30px 0}.demo h2{margin:8px 0;padding:0;border:0;font-size:22px}.demo p{font-size:14px}.stages{display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:14px;border-bottom:1px solid var(--line);padding:12px 0 20px;margin-bottom:20px}.stages span{color:#6b7f89}.stages span.active{color:var(--navy);font-weight:700}#step-title{font-weight:700;font-size:19px}button{background:var(--navy);color:white;padding:9px 18px;border:0;cursor:pointer;font:inherit;font-size:14px;margin-right:10px}#restart{background:#e8eef1;color:var(--ink)}small{color:var(--muted)}.meta{padding:10px 0;color:var(--muted);border-bottom:1px solid var(--line);font-size:13px}#source-1~p,[id^='source-']{font-size:13px;line-height:1.8}[id^='source-']:target{background:#e6f2f7} @media(max-width:1000px){aside{position:static;width:auto;max-height:260px}main{margin:0;padding:25px}h1{font-size:29px}}@media print{aside,.demo,button{display:none}main{margin:0;padding:0;max-width:none}body{background:white;font-size:11pt}h2,h3{break-after:avoid}pre,table{break-inside:avoid}a{color:inherit}}`;
const steps = [
  ['用户给出任务','目标是修用户名校验；约束是不修改密码策略。用户消息进入会话。','user: 修好登录用户名校验，其他策略别动。',0],
  ['模型提出读取请求','模型先要证据。请求编号使后面的结果能与它对应。','tool_use call_1: read_file("src/auth.ts")',1],
  ['工具真的读取文件','参数和权限通过后，执行器读取文件。返回的代码显示：长度大于等于零总会成立。','tool_result call_1: return name.length >= 0;',2],
  ['模型根据结果提出修改','新上下文包含实际代码。模型提出修正空白字符串的检查。','tool_use call_2: edit_file("src/auth.ts", "return name.trim().length > 0;")',1],
  ['授权后执行修改','范围仍是用户名校验。执行器修改文件，成功结果进入对话。','tool_result call_2: 修改已写入。',2],
  ['模型提出测试请求','修改成功不等于任务完成。还需要按空字符串、空格、普通姓名验证。','tool_use call_3: run_tests("username validation")',1],
  ['真实测试结果回传','教学模拟返回三项通过。真实工程中应使用工具实际输出；失败则回到模型继续。','tool_result call_3: 3 passed / 0 failed',3],
  ['模型向用户汇报','模型根据操作与测试证据回复。一次用户请求已经经过多次模型和工具往返。','assistant: 已修复空白用户名校验；三项测试通过，未修改密码策略。',3]
];
const js = `const steps=${JSON.stringify(steps)};let step=0;function show(){const s=steps[step];document.getElementById('step-title').textContent=s[0];document.getElementById('step-body').textContent=s[1];document.getElementById('step-record').textContent=s[2];document.getElementById('step-counter').textContent=(step+1)+' / '+steps.length;document.querySelectorAll('.stages span').forEach((el,i)=>el.classList.toggle('active',i===s[3]));document.getElementById('next').textContent=step===steps.length-1?'再看一轮':'下一步'}document.getElementById('next').onclick=()=>{step=(step+1)%steps.length;show()};document.getElementById('restart').onclick=()=>{step=0;show()};show();`;
const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Claude Code 源码深度解析</title><style>${css}</style></head><body><aside><strong>Claude Code<br>源码阅读笔记</strong><div class="eyebrow">2026-10-01 · 26 条来源</div>${nav}</aside><main><div class="eyebrow">从一句话到一连串真实操作</div><div class="meta">高中生可读 · 固定源码快照 · 原版与重写对照</div>${diagram}${content}</main><script>${js}</script></body></html>`;
fs.writeFileSync(path.join(root, stem + '.html'), html);
console.log(JSON.stringify({html:path.join(root,stem+'.html'),headings:headings.length}));
