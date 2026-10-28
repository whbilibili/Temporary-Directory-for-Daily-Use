"""Build the printable companion from the same Markdown token stream."""
from pathlib import Path
import json
import re
import html
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, XPreformatted

ROOT = Path(__file__).resolve().parent
STEM = '2026-10-01-claude-code源码深度解析'
pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
BODY = ParagraphStyle('body', fontName='STSong-Light', fontSize=10.2, leading=17.5, spaceAfter=9, wordWrap='CJK')
SMALL = ParagraphStyle('small', parent=BODY, fontSize=8.4, leading=13)
HEADINGS = {
    1: ParagraphStyle('h1', parent=BODY, fontSize=23, leading=32, spaceAfter=20),
    2: ParagraphStyle('h2', parent=BODY, fontSize=16, leading=24, spaceBefore=20, spaceAfter=12, keepWithNext=True),
    3: ParagraphStyle('h3', parent=BODY, fontSize=13, leading=21, spaceBefore=13, spaceAfter=8, keepWithNext=True),
}
CODE = ParagraphStyle('code', parent=BODY, fontSize=8.2, leading=13, leftIndent=8, backColor=colors.HexColor('#eff3f5'), borderPadding=8)

def inline(value):
    value = html.escape(value)
    value = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', lambda m: f'<link href="{m[2]}" color="#00678d">{m[1]}</link>', value)
    value = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', value)
    value = re.sub(r'`([^`]+)`', r'<font color="#003d5c">\1</font>', value)
    return value

def page(canvas, doc):
    canvas.saveState()
    canvas.setFont('STSong-Light', 8)
    canvas.setFillColor(colors.HexColor('#617682'))
    canvas.drawString(43, 23, 'Claude Code 源码深度解析 · 2026-10-01')
    canvas.drawRightString(A4[0]-43, 23, str(doc.page))
    canvas.restoreState()

story = []
for token in json.loads((ROOT/'reader-tokens.json').read_text()):
    kind = token['type']
    if kind == 'space':
        continue
    if kind == 'heading':
        story.append(Paragraph(inline(token['text']), HEADINGS.get(token['depth'], HEADINGS[3])))
    elif kind == 'paragraph':
        story.append(Paragraph(inline(token['text']), BODY))
    elif kind == 'code':
        if '用户任务 + 项目说明' in token['text']:
            flow = ['用户任务、项目说明与当前环境', '整理本次上下文', '调用模型', '结束条件满足 → 向用户回复；否则进入工具请求', '参数、hook 与权限检查', '执行或生成拒绝结果', '保存消息与真实结果 → 回到整理上下文']
            table = Table([[Paragraph(f'{i+1}. {v}', SMALL)] for i,v in enumerate(flow)], colWidths=[A4[0]-100])
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#eff3f5')),('BOX',(0,0),(-1,-1),.4,colors.HexColor('#ccdbe2')),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
            story.extend([table, Spacer(1,12)])
        else:
            story.extend([XPreformatted(html.escape(token['text']), CODE), Spacer(1,14)])
    elif kind == 'table':
        rows = [[Paragraph(inline(c['text']), SMALL) for c in token['header']]]
        rows.extend([[Paragraph(inline(c['text']), SMALL) for c in row] for row in token['rows']])
        count = len(rows[0])
        table = Table(rows, colWidths=[(A4[0]-86)/count]*count, repeatRows=1, hAlign=TA_LEFT)
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8f0f4')),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#c9d7df')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
        story.extend([table, Spacer(1,13)])
    elif kind == 'list':
        for item in token['items']:
            story.append(Paragraph('• '+inline(item['text']), BODY))
    elif kind == 'blockquote':
        story.append(Paragraph(inline(token['text']), BODY))
    else:
        raise ValueError(f'Unhandled markdown token {kind}')

out = ROOT/(STEM+'.pdf')
doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=43, rightMargin=43, topMargin=40, bottomMargin=42, title='Claude Code 为什么能自己改代码：高中生也能读懂的源码深度解析', author='Codex')
doc.build(story, onFirstPage=page, onLaterPages=page)
print(out)
