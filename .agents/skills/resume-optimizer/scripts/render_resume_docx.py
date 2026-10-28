#!/usr/bin/env python3
"""Render structured resume JSON into a concise, ATS-friendly DOCX."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ALLOWED_TOP_LEVEL = {
    "profile",
    "summary",
    "strengths",
    "experiences",
    "projects",
    "education",
    "skills",
    "additional",
}
FONT_LATIN = "Hiragino Sans GB"
# Bundled on macOS and supported by the document renderer; Word may substitute
# another sans-serif CJK font on other platforms without changing the layout.
FONT_CJK = "Hiragino Sans GB"
INK = RGBColor(31, 41, 55)
MUTED = RGBColor(75, 85, 99)
ACCENT = RGBColor(30, 64, 175)


def set_run_font(run, size: float, *, bold: bool = False, color=INK) -> None:
    run.font.name = FONT_LATIN
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.rFonts
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    fonts.set(qn("w:ascii"), FONT_LATIN)
    fonts.set(qn("w:hAnsi"), FONT_LATIN)
    fonts.set(qn("w:eastAsia"), FONT_CJK)


def set_cell_free_section(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.45)
    section.bottom_margin = Cm(1.45)
    section.left_margin = Cm(1.6)
    section.right_margin = Cm(1.6)
    section.header_distance = Cm(0.7)
    section.footer_distance = Cm(0.7)


def configure_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = FONT_LATIN
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = INK
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CJK)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(2.5)
    normal.paragraph_format.line_spacing = 1.08

    heading = doc.styles["Heading 1"]
    heading.font.name = FONT_LATIN
    heading.font.size = Pt(11)
    heading.font.bold = True
    heading.font.color.rgb = ACCENT
    heading._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CJK)
    heading.paragraph_format.space_before = Pt(7)
    heading.paragraph_format.space_after = Pt(3)
    heading.paragraph_format.keep_with_next = True

    bullet = doc.styles["List Bullet"]
    bullet.font.name = FONT_LATIN
    bullet.font.size = Pt(9.5)
    bullet.font.color.rgb = INK
    bullet._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CJK)
    bullet.paragraph_format.left_indent = Cm(0.48)
    bullet.paragraph_format.first_line_indent = Cm(-0.24)
    bullet.paragraph_format.space_before = Pt(0)
    bullet.paragraph_format.space_after = Pt(2)
    bullet.paragraph_format.line_spacing = 1.06

    if "Resume Entry" not in [style.name for style in doc.styles]:
        entry = doc.styles.add_style("Resume Entry", WD_STYLE_TYPE.PARAGRAPH)
    else:
        entry = doc.styles["Resume Entry"]
    entry.base_style = doc.styles["Normal"]
    entry.paragraph_format.space_before = Pt(2)
    entry.paragraph_format.space_after = Pt(1)
    entry.paragraph_format.keep_with_next = True


def set_keep_with_next(paragraph, value: bool = True) -> None:
    paragraph.paragraph_format.keep_with_next = value


def add_section_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph(style="Heading 1")
    set_run_font(p.add_run(title), 11, bold=True, color=ACCENT)
    pPr = p._p.get_or_add_pPr()
    border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), "CBD5E1")
    border.append(bottom)
    pPr.append(border)


def add_labeled_entry(doc: Document, left: str, right: str = "", subtitle: str = "") -> None:
    p = doc.add_paragraph(style="Resume Entry")
    set_run_font(p.add_run(left), 10, bold=True)
    if right:
        set_run_font(p.add_run(f"  |  {right}"), 9, color=MUTED)
    if subtitle:
        set_run_font(p.add_run(f"\n{subtitle}"), 9, color=MUTED)


def add_bullets(doc: Document, bullets: list[str]) -> None:
    for text in bullets:
        if not str(text).strip():
            continue
        p = doc.add_paragraph(style="List Bullet")
        set_run_font(p.add_run(str(text).strip()), 9.5)


def clean_join(values: list[Any], separator: str = "  |  ") -> str:
    return separator.join(str(value).strip() for value in values if str(value).strip())


def validate(data: dict[str, Any]) -> None:
    unknown = sorted(set(data) - ALLOWED_TOP_LEVEL)
    if unknown:
        raise ValueError(f"Unsupported top-level fields: {', '.join(unknown)}")
    profile = data.get("profile")
    if not isinstance(profile, dict) or not str(profile.get("name", "")).strip():
        raise ValueError("profile.name is required")
    for field in ("strengths", "experiences", "projects", "education", "skills", "additional"):
        if field in data and not isinstance(data[field], list):
            raise ValueError(f"{field} must be a list")


def build_resume(data: dict[str, Any]) -> Document:
    validate(data)
    doc = Document()
    set_cell_free_section(doc)
    configure_styles(doc)

    profile = data["profile"]
    name = str(profile["name"]).strip()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(1)
    set_run_font(p.add_run(name), 20, bold=True, color=INK)

    target_role = str(profile.get("target_role", "")).strip()
    if target_role:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(3)
        set_run_font(p.add_run(target_role), 10.5, bold=True, color=ACCENT)

    contacts = [profile.get("location", ""), profile.get("phone", ""), profile.get("email", "")]
    contacts.extend(profile.get("links", []) or [])
    contact_text = clean_join(contacts)
    if contact_text:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(5)
        set_run_font(p.add_run(contact_text), 8.8, color=MUTED)

    summary = str(data.get("summary", "")).strip()
    if summary:
        add_section_heading(doc, "职业概述")
        p = doc.add_paragraph()
        set_run_font(p.add_run(summary), 9.5)

    strengths = [str(x).strip() for x in data.get("strengths", []) if str(x).strip()]
    if strengths:
        add_section_heading(doc, "核心优势")
        add_bullets(doc, strengths)

    experiences = data.get("experiences", [])
    if experiences:
        add_section_heading(doc, "工作经历")
        for item in experiences:
            left = clean_join([item.get("company", ""), item.get("title", "")], "｜")
            right = clean_join([item.get("period", ""), item.get("location", "")], "｜")
            add_labeled_entry(doc, left, right)
            add_bullets(doc, item.get("bullets", []) or [])

    projects = data.get("projects", [])
    if projects:
        add_section_heading(doc, "重点项目")
        for item in projects:
            left = clean_join([item.get("name", ""), item.get("role", "")], "｜")
            add_labeled_entry(doc, left, str(item.get("period", "")).strip())
            add_bullets(doc, item.get("bullets", []) or [])

    education = data.get("education", [])
    if education:
        add_section_heading(doc, "教育背景")
        for item in education:
            left = clean_join([item.get("school", ""), item.get("degree", "")], "｜")
            add_labeled_entry(doc, left, str(item.get("period", "")).strip())

    skills = [str(x).strip() for x in data.get("skills", []) if str(x).strip()]
    if skills:
        add_section_heading(doc, "专业能力")
        add_bullets(doc, skills)

    additional = [str(x).strip() for x in data.get("additional", []) if str(x).strip()]
    if additional:
        add_section_heading(doc, "其他信息")
        add_bullets(doc, additional)

    core = doc.core_properties
    core.title = f"{name} - 简历"
    core.subject = target_role or "求职简历"
    core.author = name
    core.keywords = "resume, CV, 简历"
    return doc


def sanitize_filename(value: str) -> str:
    value = re.sub(r"[\\/:*?\"<>|]+", "-", value).strip(" .-")
    return value or "resume"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 resume JSON")
    parser.add_argument("--output", type=Path, help="Output DOCX path")
    parser.add_argument("--overwrite", action="store_true", help="Replace an existing output file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        with args.input.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        validate(data)
        profile = data["profile"]
        if args.output:
            output = args.output
        else:
            base = clean_join([profile.get("name", ""), profile.get("target_role", ""), "简历"], "-")
            output = args.input.parent / f"{sanitize_filename(base)}.docx"
        if output.suffix.lower() != ".docx":
            raise ValueError("output path must end with .docx")
        if output.exists() and not args.overwrite:
            raise FileExistsError(f"Output exists: {output}. Use --overwrite to replace it.")
        output.parent.mkdir(parents=True, exist_ok=True)
        build_resume(data).save(output)
        check = Document(output)
        nonempty = [p.text.strip() for p in check.paragraphs if p.text.strip()]
        if len(nonempty) < 3:
            raise RuntimeError("Generated document failed structural validation")
        print(f"Created {output} ({len(nonempty)} non-empty paragraphs)")
        return 0
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
