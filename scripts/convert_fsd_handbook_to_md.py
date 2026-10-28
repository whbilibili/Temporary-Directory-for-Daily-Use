from pathlib import Path

from docx import Document
from docx.document import Document as DocumentType
from docx.table import Table
from docx.text.paragraph import Paragraph


SOURCE = Path(
    "/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/"
    "2026-09-10-FSD项目面试问答手册与产品指标体系指南.docx"
)
OUTPUT = Path(
    "/Users/wanghong/Projects/Temporary-Directory-for-Daily-Use/inbox/"
    "2026-09-14-FSD项目面试问答手册与产品指标体系指南.md"
)


def iter_blocks(document):
    """Yield paragraphs and tables in their original document order."""
    parent = document.element.body
    for child in parent.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, document)
        elif child.tag.endswith("}tbl"):
            yield Table(child, document)


def render_runs(paragraph):
    pieces = []
    for run in paragraph.runs:
        text = run.text.replace("\n", "  \n")
        if not text:
            continue
        if run.bold and run.italic:
            text = f"***{text}***"
        elif run.bold:
            text = f"**{text}**"
        elif run.italic:
            text = f"*{text}*"
        pieces.append(text)
    return "".join(pieces).strip()


def render_metadata(paragraph):
    """Render the six-run question metadata row as readable Markdown."""
    runs = [run for run in paragraph.runs if run.text]
    if len(runs) < 6 or runs[0].text.strip() != "类型":
        return None
    labels = {
        "类型": "类型",
        "追问来源": "追问来源",
        "事实属性": "事实边界",
    }
    output = []
    for index in range(0, len(runs) - 1, 2):
        label = labels.get(runs[index].text.strip(), runs[index].text.strip())
        value = runs[index + 1].text.strip()
        output.append(f"- **{label}：**{value}")
    return output


def render_labeled_paragraph(paragraph):
    runs = [run for run in paragraph.runs if run.text]
    if len(runs) < 2 or not runs[0].bold:
        return None
    label = runs[0].text.strip()
    if label not in {"回答思路", "推荐回答", "考察点", "面试官想听到的", "避雷点"}:
        return None
    value = "".join(run.text for run in runs[1:]).strip()
    return f"**{label}：**{value}"


def clean_cell(cell):
    text = "<br>".join(p.text.strip() for p in cell.paragraphs if p.text.strip())
    return text.replace("|", "\\|")


def render_table(table):
    rows = [[clean_cell(cell) for cell in row.cells] for row in table.rows]
    if not rows:
        return []
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]
    output = [
        "| " + " | ".join(rows[0]) + " |",
        "| " + " | ".join(["---"] * width) + " |",
    ]
    output.extend("| " + " | ".join(row) + " |" for row in rows[1:])
    return output


def convert():
    document: DocumentType = Document(SOURCE)
    lines = []
    for block in iter_blocks(document):
        if isinstance(block, Table):
            table_lines = render_table(block)
            if table_lines:
                lines.extend(table_lines)
                lines.append("")
            continue

        text = render_runs(block)
        if not text:
            continue

        style = block.style.name if block.style is not None else "Normal"
        metadata = render_metadata(block)
        labeled = render_labeled_paragraph(block)
        if style == "Title":
            lines.extend([f"# {block.text.strip()}", ""])
        elif style == "Heading 1":
            lines.extend([f"## {block.text.strip()}", ""])
        elif style == "Heading 2":
            lines.extend([f"### {block.text.strip()}", ""])
        elif style == "Heading 3":
            lines.extend([f"#### {block.text.strip()}", ""])
        elif style == "List Bullet 2":
            lines.extend([f"  - {text}", ""])
        elif style.startswith("List Bullet"):
            lines.extend([f"- {text}", ""])
        elif style.startswith("List Number"):
            lines.extend([f"1. {text}", ""])
        elif metadata is not None:
            lines.extend(metadata)
            lines.append("")
        elif labeled is not None:
            lines.extend([labeled, ""])
        else:
            lines.extend([text, ""])

    content = "\n".join(lines).rstrip() + "\n"
    OUTPUT.write_text(content, encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    convert()
