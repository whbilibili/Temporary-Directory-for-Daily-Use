"""Render the saved research matrix and report to local HTML/PDF; no network access."""
from pathlib import Path
import html
import json
import re
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/04-engineering/research/langgraph-ui-2026-10-13'
report=(OUT/'REPORT.md').read_text()
data=json.loads((OUT/'comparison.json').read_text())
sources={s['id']:s for s in data['sources']}

def inline(value, pdf=False):
    value=html.escape(value)
    value=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',lambda m: (f'<link href="{m[2]}" color="#235a77">{m[1]}</link>' if pdf else f'<a href="{m[2]}" target="_blank" rel="noopener">{m[1]}</a>'),value)
    value=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',value)
    value=re.sub(r'`([^`]+)`',r'\1' if pdf else r'<code>\1</code>',value)
    return value

def blocks(markdown):
    lines=markdown.splitlines();i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line:i+=1;continue
        if line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                cells=[c.strip() for c in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?',c.replace(' ','')) for c in cells):rows.append(cells)
                i+=1
            yield 'table',rows;continue
        match=re.match(r'^(#{1,4}) (.+)',line)
        if match:yield 'h'+str(len(match[1])),match[2]
        elif line.startswith('- '):yield 'bullet',line[2:]
        else:yield 'p',line
        i+=1

def render_md(markdown):
    result=[]
    for kind,value in blocks(markdown):
        if kind=='table':
            result.append('<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+inline(c)+'</th>' for c in value[0])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+inline(c)+'</td>' for c in row)+'</tr>' for row in value[1:])+'</tbody></table></div>')
        elif kind=='bullet':result.append('<p class="bullet">• '+inline(value)+'</p>')
        else:result.append(f'<{kind}>{inline(value)}</{kind}>')
    return ''.join(result)

pre=report.split('## 六个维度详解')[0]
post='## 横向判断与组合建议'+report.split('## 横向判断与组合建议',1)[1]
candidates=[]
for f in data['frameworks']:
    rows=[]
    for d in f['dimensions']:
        rows.append('<h4>'+html.escape(d['dimension'])+'</h4><div class="table-wrap"><table><thead><tr><th>检查项</th><th>功能与实施条件</th><th>证据</th></tr></thead><tbody>')
        for r in d['rows']:
            evidence=' '.join(f'<a href="{sources[s]["url"]}" target="_blank" rel="noopener">{s}</a>' for s in r['sources'])
            rows.append(f'<tr class="check-row"><td>{html.escape(r["item"])}</td><td><span class="badge">{html.escape(r["status"])}</span><br>{html.escape(r["detail"])}</td><td class="refs">{evidence}</td></tr>')
        rows.append('</tbody></table></div>')
    name=html.escape(f['name'])
    candidates.append(f'<section class="candidate" id="{name.replace(" ","-")}" data-name="{name}"><h3>{name}</h3><p class="position">{html.escape(f["positioning"])}</p><p><b>接入边界：</b>{html.escape(f["langgraph_connection"])}</p>'+''.join(rows)+f'<p><b>最适合：</b>{html.escape(f["best_for"])}</p><p><b>最不适合：</b>{html.escape(f["not_for"])}</p></section>')
css='''*{box-sizing:border-box}body{margin:0;background:#edf1f4;color:#20313f;font:14px/1.75 "PingFang SC","Microsoft YaHei",sans-serif}header{background:#003d5c;color:white;padding:34px 5vw}header small{letter-spacing:2px;color:#a9c5d5}header h1{font-size:29px;margin:8px 0 12px}header p{color:#c5d6df}.toolbar{position:sticky;top:0;z-index:4;background:white;border-bottom:1px solid #ccd7df;padding:13px 5vw;display:flex;gap:12px;align-items:center;flex-wrap:wrap}.toolbar input,.toolbar select,.toolbar button{font:inherit;padding:8px 12px;border:1px solid #b4c5d0;background:white;color:#174960}.toolbar input{min-width:260px}.toolbar button{cursor:pointer}.metrics{display:grid;grid-template-columns:repeat(4,1fr);background:#fff;border-bottom:1px solid #d3dfe6}.metrics div{padding:18px;text-align:center;border-right:1px solid #d3dfe6}.metrics strong{display:block;color:#003d5c;font-size:25px}.metrics small{color:#6b7a84}.body{max-width:1240px;margin:0 auto;background:white;padding:35px 40px}h1{font-size:27px}h2{font-size:23px;color:#003d5c;border-bottom:2px solid #adc3d0;padding-bottom:9px;margin-top:40px}h3{font-size:25px;background:#003d5c;color:white;padding:14px 20px;margin:40px -20px 16px;scroll-margin-top:80px}h4{font-size:16px;color:#174960;margin:22px 0 9px}.position{font-size:17px;color:#174960;font-weight:500}.table-wrap{overflow-x:auto;margin:16px 0}table{border-collapse:collapse;width:100%;font-size:13px}th{text-align:left;background:#e8f0f5;color:#003d5c}th,td{padding:11px 13px;border:1px solid #d7e0e6;vertical-align:top}td:first-child{min-width:130px}.refs{width:100px}.candidate td:nth-child(2){width:70%}a{color:#20618a;text-decoration:underline;text-underline-offset:3px}code{font-size:12px;background:#f0f3f5;padding:1px 4px}.badge{display:inline-block;font-size:11px;padding:1px 6px;background:#e9f0f4;color:#24566a;margin-bottom:4px}.bullet{margin:6px 0}footer{padding:22px;text-align:center;color:#738a98;font-size:12px}.hidden{display:none}@media(max-width:700px){.body{padding:22px 16px}.toolbar{padding:12px 16px}.metrics{grid-template-columns:1fr 1fr}h3{margin-left:0;margin-right:0}header h1{font-size:24px}}@media print{body{background:white}.toolbar{display:none}.body{padding:0;max-width:none}header{padding:20px}h2,h3,h4{break-after:avoid}tr{break-inside:avoid}.hidden{display:block}.metrics strong{font-size:18px}a{color:#20313f}header,th,h3{-webkit-print-color-adjust:exact;print-color-adjust:exact}}'''
js='''const q=document.getElementById('query'),pick=document.getElementById('framework');function filter(){const term=q.value.toLowerCase();document.querySelectorAll('.candidate').forEach(card=>{let selected=pick.value==='all'||card.dataset.name===pick.value;let match=card.textContent.toLowerCase().includes(term);card.classList.toggle('hidden',!selected||!match);});}q.addEventListener('input',filter);pick.addEventListener('change',filter);document.getElementById('print').addEventListener('click',()=>window.print());'''
options=''.join('<option>'+html.escape(f['name'])+'</option>' for f in data['frameworks'])
page='<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LangGraph Web UI 选型调研</title><style>'+css+'</style></head><body><header><small>AI PM SKILL OS · RESEARCH</small><h1>LangGraph 对话式 Web UI 选型</h1><p>官方资料核验 · 2026-10-13 · 选型建议，尚未完成候选兼容性 POC</p></header><div class="toolbar"><input id="query" aria-label="搜索功能" placeholder="搜索候选或功能，如 Cron / JWT / PTY"><select id="framework" aria-label="选择候选"><option value="all">全部候选</option>'+options+'</select><button id="print">打印 / 导出 PDF</button></div><div class="metrics"><div><strong>6</strong><small>候选方案</small></div><div><strong>6</strong><small>分析维度</small></div><div><strong>132</strong><small>功能检查点</small></div><div><strong>78</strong><small>官方资料入口</small></div></div><main class="body">'+render_md(pre)+'<h2>六个维度详解</h2>'+''.join(candidates)+render_md(post)+'</main><footer>“原生 UI”不等于已经接通执行与权限；未确认项保留在矩阵中。</footer><script>'+js+'</script></body></html>'
(OUT/'REPORT.html').write_text(page)

pdfmetrics.registerFont(TTFont('ResearchCJK', '/System/Library/Fonts/Supplemental/Arial Unicode.ttf'))
pdfmetrics.registerFontFamily('ResearchCJK',normal='ResearchCJK',bold='ResearchCJK',italic='ResearchCJK',boldItalic='ResearchCJK')
styles={}
for name,size,leading,color in [('body',9.5,14,'#263944'),('h1',21,28,'#003d5c'),('h2',16,22,'#003d5c'),('h3',14,20,'#003d5c'),('h4',11,17,'#174960'),('cell',8.3,12,'#263944')]:
    styles[name]=ParagraphStyle(name,fontName='ResearchCJK',fontSize=size,leading=leading,textColor=colors.HexColor(color),wordWrap='CJK',spaceAfter=7,keepWithNext=name.startswith('h'))
styles['head']=ParagraphStyle('head',parent=styles['cell'],textColor=colors.white)
flow=[]
for kind,value in blocks(report):
    if kind=='table':
        count=len(value[0]);widths={3:[100,339,72],5:[69,69,72,189,112],4:[108,86,153,164]}.get(count,[511/count]*count)
        cells=[]
        for idx,row in enumerate(value):
            cells.append([Paragraph(inline(c,True),styles['head' if idx==0 else 'cell']) for c in row])
        table=LongTable(cells,colWidths=widths,repeatRows=1,hAlign='LEFT')
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#003d5c')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#cfdae0')),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f5f8fa')])]))
        flow.extend([table,Spacer(1,10)])
    else:
        text=inline(value,True)
        if kind=='bullet':text='- '+text
        flow.append(Paragraph(text,styles.get(kind,styles['body'])))

def decorate(canvas,doc):
    canvas.saveState();canvas.setFont('ResearchCJK',8);canvas.setFillColor(colors.HexColor('#667e8c'))
    canvas.drawString(42,22,'LangGraph Web UI | 2026-10-13 | 官方文档选型研究，未安装验证')
    canvas.drawRightString(A4[0]-42,22,str(doc.page));canvas.restoreState()
SimpleDocTemplate(str(OUT/'REPORT.pdf'),pagesize=A4,rightMargin=42,leftMargin=42,topMargin=36,bottomMargin=40,title='LangGraph 对话式 Web UI 选型调研',author='AI PM Skill OS').build(flow,onFirstPage=decorate,onLaterPages=decorate)
print('HTML/PDF generated:',OUT)
