# Resume Document Output

## Structured input

`scripts/render_resume_docx.py` accepts UTF-8 JSON with this shape. Omit empty optional sections.

```json
{
  "profile": {
    "name": "姓名",
    "target_role": "高级产品经理｜研发效能 / AI 平台",
    "location": "城市",
    "phone": "手机号",
    "email": "邮箱",
    "links": ["个人主页或作品集"]
  },
  "summary": "2–4 句职业概述。",
  "strengths": ["核心优势 1", "核心优势 2"],
  "experiences": [
    {
      "company": "公司",
      "title": "职位",
      "period": "2022.01–至今",
      "location": "城市",
      "bullets": ["包含行动、范围与结果的经历描述"]
    }
  ],
  "projects": [
    {
      "name": "项目名称",
      "role": "项目角色",
      "period": "时间",
      "bullets": ["项目经历"]
    }
  ],
  "education": [
    {
      "school": "学校",
      "degree": "学历与专业",
      "period": "时间"
    }
  ],
  "skills": ["产品能力：……", "技术理解：……"],
  "additional": ["语言、证书或其他相关信息"]
}
```

The generator rejects missing name and unsupported top-level fields. Before generation, remove review commentary and unresolved `[待确认：…]` markers unless the user explicitly wants a draft.

## Generate DOCX

Use the workspace-authorized Python runtime and ensure `python-docx` is available:

```bash
python scripts/render_resume_docx.py resume.json --output "姓名-目标岗位-简历.docx"
```

Use `--overwrite` only when the user authorized replacing the target file.

## Layout contract

- A4 portrait, single column, 16 mm side margins, restrained typography.
- ATS-safe standard section names and no tables for visual layout.
- Name and positioning line at the top; contact details remain selectable text.
- Real Word paragraph styles and list numbering; no text boxes, icons, charts, ratings, or progress bars.
- Prefer one to two pages, but never remove decisive evidence merely to hit a page count.
- Default filename: `姓名-目标岗位-简历.docx`, sanitized for the filesystem.

## QA

1. Re-open the generated DOCX programmatically and confirm expected sections and paragraph count.
2. Render to page PNGs using the available document renderer.
   - If a macOS Codex renderer shows missing Chinese glyphs, use a temporary Fontconfig file whose `<dir>` entries include `/System/Library/Fonts` and `/System/Library/Fonts/Supplemental`, then re-render with `FONTCONFIG_FILE` pointing to it.
3. Inspect every page for clipping, unexpected blank pages, cramped spacing, awkward page breaks, missing glyphs, and inconsistent hierarchy.
4. Revise and re-render until clean.
5. Deliver only the final DOCX unless the user asks for QA artifacts.
