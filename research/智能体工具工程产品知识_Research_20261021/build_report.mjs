import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { marked } = require("marked");
const { chromium } = require("playwright");

const reportDir = path.dirname(fileURLToPath(import.meta.url));
const mdPath = path.join(reportDir, "research_report_20261021_agent_tools_engineering_product.md");
const htmlPath = path.join(reportDir, "research_report_20261021_agent_tools_engineering_product.html");
const pdfPath = path.join(reportDir, "research_report_20261021_agent_tools_engineering_product.pdf");
const templatePath = "/Users/wanghong/.codex/skills/deep-research/templates/mckinsey_report_template.html";

const markdown = fs.readFileSync(mdPath, "utf8");
const template = fs.readFileSync(templatePath, "utf8");
const bibliographyMarker = "## Bibliography（参考文献）";
const appendixMarker = "## Appendix: Methodology（方法论附录）";
const [beforeBib, afterBib = ""] = markdown.split(bibliographyMarker);
const [bibliographyBody, appendixBody = ""] = afterBib.split(appendixMarker);

function decorate(html) {
  return html
    .replaceAll("<h2>", '<h2 class="section-title">')
    .replaceAll("<h3>", '<h3 class="subsection-title">')
    .replaceAll("<h4>", '<h4 class="subsubsection-title">')
    .replaceAll("<table>", '<table class="data-table">');
}

let contentHtml = decorate(marked.parse(beforeBib + "\n\n" + appendixMarker + "\n\n" + appendixBody));
contentHtml = contentHtml.replace(/<h1>[\s\S]*?<\/h1>/, "");
contentHtml = contentHtml.replace(/\[(\d+)\]/g, '<a class="citation" href="#ref-$1">[$1]</a>');

let bibliographyHtml = decorate(marked.parse(bibliographyBody));
bibliographyHtml = bibliographyHtml.replace(/<p>\[(\d+)\]\s*/g, '<p class="bib-entry" id="ref-$1"><span class="bib-number">[$1]</span> ');

const metrics = `
<div class="metrics-dashboard">
  <div class="metric"><span class="metric-number">30</span><span class="metric-label">一手来源</span></div>
  <div class="metric"><span class="metric-number">8</span><span class="metric-label">核心发现</span></div>
  <div class="metric"><span class="metric-number">100</span><span class="metric-label">产品面试题</span></div>
  <div class="metric"><span class="metric-number">6</span><span class="metric-label">产品能力层</span></div>
</div>`;

const printCss = `
<style>
@page { size: A4; margin: 18mm 15mm 20mm 15mm; @bottom-center { content: counter(page); font-size: 8pt; color: #667085; } }
@media print {
  body { font-size: 9.5pt; line-height: 1.55; }
  .container { max-width: 100%; }
  .header { padding: 16pt 22pt; }
  .content { padding: 14pt 20pt; }
  .metrics-dashboard { display: table; width: 100%; }
  .metric { display: table-cell; width: 25%; padding: 9pt 6pt; }
  .metric-number { font-size: 20pt; }
  h1, h2, h3, h4 { page-break-after: avoid; }
  p { orphans: 3; widows: 3; }
  table, blockquote, .metric, .bib-entry { page-break-inside: avoid; }
  .data-table { font-size: 7.5pt; }
  .data-table th, .data-table td { padding: 5pt 6pt; }
  .bib-entry { font-size: 7.5pt; line-height: 1.35; margin-bottom: 5pt; }
  a { color: #003d5c; text-decoration: none; }
}
blockquote { margin: 12px 0; padding: 10px 14px; background: #f8f9fa; border-left: 3px solid #003d5c; }
code { background: #f2f4f7; padding: 1px 4px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.subsubsection-title { margin: 18px 0 8px; font-size: 14px; }
</style>`;

let html = template
  .replaceAll("{{TITLE}}", "智能体工具、工程与产品知识深度研究")
  .replaceAll("{{DATE}}", "2026-10-21")
  .replaceAll("{{SOURCE_COUNT}}", "30")
  .replace("{{METRICS_DASHBOARD}}", metrics)
  .replace("{{CONTENT}}", contentHtml)
  .replace("{{BIBLIOGRAPHY}}", bibliographyHtml)
  .replace("</head>", `${printCss}\n</head>`)
  .replace('<html lang="en">', '<html lang="zh-CN">');

fs.writeFileSync(htmlPath, html, "utf8");

const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
await page.goto(pathToFileURL(htmlPath).href, { waitUntil: "load" });
await page.pdf({ path: pdfPath, format: "A4", printBackground: true, preferCSSPageSize: true });
await browser.close();

console.log(JSON.stringify({ htmlPath, pdfPath }));
