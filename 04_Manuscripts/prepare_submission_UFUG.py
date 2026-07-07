# -*- coding: utf-8 -*-
"""Urban Forestry & Urban Greening 投稿用パッケージを生成する。"""

# カバーレター・DOCX 生成文は英語長文のため行長制限を緩和
# flake8: noqa: E501

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

ROOT = Path(__file__).parent
PKG = ROOT / "submission_package_UFUG"
FIGURES_SRC = ROOT.parent / "results" / "figures"
DATE_TAG = "20260707"

SRC_MS = ROOT / "Manuscript_UFUG.docx"
SRC_SUPP = ROOT / "Supplementary_Tables_UFUG.docx"

MANUSCRIPT_OUT = PKG / f"Manuscript_UFUG_anonymous_{DATE_TAG}.docx"
TITLE_OUT = PKG / f"TitlePage_UFUG_{DATE_TAG}.docx"
COVER_OUT = PKG / f"CoverLetter_UFUG_{DATE_TAG}.docx"
HIGHLIGHTS_OUT = PKG / f"Highlights_UFUG_{DATE_TAG}.docx"
COI_OUT = PKG / f"Declaration_of_Competing_Interest_UFUG_{DATE_TAG}.docx"
SUPP_OUT = PKG / f"Supplementary_Tables_UFUG_{DATE_TAG}.docx"

TABLE3_LEGEND = "†p<0.10, *p<0.05, **p<0.01, ***p<0.001"

HIGHLIGHTS = [
    "Prefecture greenspace quantity did not predict psychiatric prescriptions in Japan",
    "Spatial regression confirmed null association after socioeconomic adjustment",
    "Administrative greenspace ratio is a weak mental health exposure proxy",
    "Urban-rural interaction tests showed no effect modification",
    "Findings caution use of land-cover metrics in urban greening policy",
]

FIGURE_MAP = {
    "Fig1.png": "choropleth_greenspace.png",
    "Fig2.png": "choropleth_prescription.png",
    "Fig3.png": "lisa_map_prescription.png",
}

FONT_NAME = "Times New Roman"
FONT_BLACK = RGBColor(0, 0, 0)
ISO_DATE_RE = re.compile(r"^20\d{2}-\d{2}-\d{2}$")


def _delete_paragraph(paragraph) -> None:
    """段落をドキュメントから削除する。"""
    element = paragraph._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)


def _set_run_font_black_tnr(run, *, size_pt: float | None = 12, bold: bool | None = None) -> None:
    """Run を Times New Roman・黒に統一し、テーマ色を除去する。"""
    run.font.name = FONT_NAME
    run.font.color.rgb = FONT_BLACK
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if bold is not None:
        run.bold = bold

    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is not None:
        for attr in list(r_fonts.attrib):
            if "theme" in attr.lower():
                del r_fonts.attrib[attr]
        r_fonts.set(qn("w:ascii"), FONT_NAME)
        r_fonts.set(qn("w:hAnsi"), FONT_NAME)

    color = r_pr.find(qn("w:color"))
    if color is not None:
        for attr in list(color.attrib):
            if "theme" in attr.lower():
                del color.attrib[attr]
        color.set(qn("w:val"), "000000")


def _normalize_paragraph_fonts(paragraph, *, size_pt: float = 12, bold: bool = False) -> None:
    """段落内の全 Run を Times New Roman・黒に統一する。"""
    if not paragraph.runs:
        paragraph.add_run(paragraph.text)
    for run in paragraph.runs:
        _set_run_font_black_tnr(run, size_pt=size_pt, bold=bold)


def _normalize_style_fonts(doc: Document) -> None:
    """文書スタイルのフォント・色を Times New Roman・黒に設定する。"""
    for style_name in ("Normal", "Title", "Date", "Heading 1", "Heading 2", "Heading 3"):
        try:
            style = doc.styles[style_name]
        except KeyError:
            continue
        style.font.name = FONT_NAME
        style.font.color.rgb = FONT_BLACK


def remove_quarto_date_paragraph(doc: Document) -> None:
    """Quarto が挿入する Date 段落（YYYY-MM-DD）を削除する。"""
    for para in list(doc.paragraphs):
        style_name = para.style.name if para.style else ""
        text = para.text.strip()
        if style_name == "Date" or ISO_DATE_RE.fullmatch(text):
            _delete_paragraph(para)


def normalize_manuscript_typography(doc: Document) -> None:
    """タイトル・見出し・本文を Times New Roman・黒に統一する（Elsevier 投稿体裁）。"""
    _normalize_style_fonts(doc)

    for para in doc.paragraphs:
        style_name = para.style.name if para.style else ""
        if style_name == "Title":
            para.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _normalize_paragraph_fonts(para, size_pt=14, bold=True)
        elif style_name.startswith("Heading"):
            _normalize_paragraph_fonts(para, size_pt=12, bold=True)
        else:
            _normalize_paragraph_fonts(para, size_pt=12, bold=False)

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    _normalize_paragraph_fonts(para, size_pt=12, bold=False)


def sanitize_docx_package(path: Path) -> None:
    """Word コアメタデータの削除と comments.xml の除去。"""
    with zipfile.ZipFile(path, "r") as zin:
        names = zin.namelist()
        files = {name: zin.read(name) for name in names}

    core = files["docProps/core.xml"].decode("utf-8")
    for tag in ("dc:creator", "cp:lastModifiedBy", "dc:title", "dc:subject"):
        core = re.sub(rf"<{tag}[^>]*>.*?</{tag}>", f"<{tag}/>", core, flags=re.DOTALL)
    files["docProps/core.xml"] = core.encode("utf-8")

    drop = {
        "word/comments.xml",
        "word/commentsExtended.xml",
        "word/_rels/comments.xml.rels",
    }
    names = [n for n in names if n not in drop]
    files = {k: v for k, v in files.items() if k not in drop}

    rels_key = "word/_rels/document.xml.rels"
    if rels_key in files:
        rels = files[rels_key].decode("utf-8")
        rels = re.sub(
            r'<Relationship[^>]*Type="[^"]*/comments"[^>]*/>\s*',
            "",
            rels,
        )
        files[rels_key] = rels.encode("utf-8")

    tmp = path.with_suffix(".tmp.docx")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for name in names:
            zout.writestr(name, files[name])
    tmp.replace(path)


def _set_default_style(doc: Document) -> None:
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)


def _add_heading(doc: Document, text: str, level: int = 1) -> None:
    doc.add_heading(text, level=level)


def _add_para(doc: Document, text: str, *, bold: bool = False) -> None:
    para = doc.add_paragraph()
    run = para.add_run(text)
    run.bold = bold
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)


def _add_bullet(doc: Document, text: str) -> None:
    para = doc.add_paragraph(style="List Bullet")
    run = para.add_run(text)
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)


def _save_aux_docx(doc: Document, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    sanitize_docx_package(path)


def enable_line_numbering(doc: Document) -> None:
    """セクションに連続行番号を付与する（UFUG 査読要件）。"""
    for section in doc.sections:
        sect_pr = section._sectPr
        existing = sect_pr.find(qn("w:lnNumType"))
        if existing is not None:
            sect_pr.remove(existing)
        ln_num = OxmlElement("w:lnNumType")
        ln_num.set(qn("w:countBy"), "1")
        ln_num.set(qn("w:restart"), "continuous")
        ln_num.set(qn("w:start"), "1")
        sect_pr.append(ln_num)


def apply_double_spacing(doc: Document) -> None:
    """本文を倍行間に設定する。"""
    for para in doc.paragraphs:
        fmt = para.paragraph_format
        fmt.line_spacing_rule = WD_LINE_SPACING.DOUBLE
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(0)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    fmt = para.paragraph_format
                    fmt.line_spacing_rule = WD_LINE_SPACING.DOUBLE


def remove_embedded_images(doc: Document) -> None:
    """図は別ファイル提出のため、埋め込み画像を削除する。"""
    from docx.oxml.ns import qn as _qn

    body = doc.element.body
    for drawing in body.findall(".//" + _qn("w:drawing")):
        parent = drawing.getparent()
        if parent is not None:
            parent.remove(drawing)
    for pict in body.findall(".//" + _qn("w:pict")):
        parent = pict.getparent()
        if parent is not None:
            parent.remove(pict)


def set_para_text(para, text: str) -> None:
    if not para.runs:
        para.add_run(text)
        return
    para.runs[0].text = text
    for run in para.runs[1:]:
        run.text = ""


def fix_table3_formatting(doc: Document) -> None:
    """Table 3 凡例と AIC 強調を整える。"""
    for i, para in enumerate(doc.paragraphs):
        if para.text.strip().startswith("Table 3. Spatial Regression"):
            if i + 1 < len(doc.paragraphs):
                set_para_text(doc.paragraphs[i + 1], TABLE3_LEGEND)
            break
    for tbl in doc.tables:
        if not tbl.rows:
            continue
        header = " ".join(c.text for c in tbl.rows[0].cells)
        if "SDM" not in header or "OLS" not in header:
            continue
        for row in tbl.rows:
            if row.cells[0].text.strip() == "AIC" and len(row.cells) > 3:
                cell = row.cells[3]
                cell.text = "1368.48"
                if cell.paragraphs[0].runs:
                    cell.paragraphs[0].runs[0].bold = True


def format_anonymous_manuscript(src: Path, dest: Path) -> None:
    """匿名原稿 DOCX を UFUG 規定に合わせて整形する。"""
    doc = Document(str(src))
    remove_embedded_images(doc)
    remove_quarto_date_paragraph(doc)
    fix_table3_formatting(doc)
    apply_double_spacing(doc)
    enable_line_numbering(doc)
    _set_default_style(doc)
    normalize_manuscript_typography(doc)
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(dest))
    sanitize_docx_package(dest)


def render_quarto() -> None:
    """Quarto で UFUG 原稿・補足表を DOCX レンダリングする。"""
    for qmd in ("Manuscript_UFUG.qmd", "Supplementary_Tables_UFUG.qmd"):
        cmd = ["quarto", "render", str(ROOT / qmd), "--to", "docx"]
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                f"quarto render failed for {qmd}:\n{result.stderr}\n{result.stdout}"
            )


def build_title_page(path: Path) -> None:
    doc = Document()
    _set_default_style(doc)
    _add_heading(doc, "Title Page — Urban Forestry & Urban Greening", level=1)
    doc.add_paragraph()
    _add_heading(doc, "Full Title", level=2)
    _add_para(
        doc,
        "Not All Environmental Indicators Travel: Lessons from Greenspace and "
        "Mental Health Service Use in Japan",
    )
    _add_heading(doc, "Authors", level=2)
    _add_para(doc, "Haruki Saito^a,*^ and Tetsuya Ohira^a,b^")
    _add_para(
        doc,
        "^a^ Department of Epidemiology, Fukushima Medical University School of "
        "Medicine, 1 Hikarigaoka, Fukushima-shi, Fukushima 960-1295, Japan",
    )
    _add_para(
        doc,
        "^b^ Radiation Medical Science Center for the Fukushima Health Management "
        "Survey, Fukushima Medical University, Fukushima, Japan",
    )
    doc.add_paragraph()
    _add_heading(doc, "Corresponding Author", level=2)
    for line in [
        "Haruki Saito",
        "Department of Epidemiology, Fukushima Medical University School of Medicine",
        "1 Hikarigaoka, Fukushima-shi, Fukushima 960-1295, Japan",
        "Email: m211039@fmu.ac.jp",
        "ORCID: 0009-0009-7890-6068",
    ]:
        _add_para(doc, line)
    doc.add_paragraph()
    _add_heading(doc, "Co-author", level=2)
    for line in [
        "Tetsuya Ohira",
        "Department of Epidemiology, Fukushima Medical University School of Medicine",
        "Radiation Medical Science Center for the Fukushima Health Management Survey, "
        "Fukushima Medical University, Fukushima, Japan",
        "Email: teoohira@fmu.ac.jp",
        "ORCID: 0000-0003-4532-7165",
    ]:
        _add_para(doc, line)
    doc.add_paragraph()
    _add_heading(doc, "Article Type", level=2)
    _add_para(doc, "Original Paper")
    doc.add_paragraph()
    _add_heading(doc, "Submission Information", level=2)
    for line in [
        "Journal: Urban Forestry & Urban Greening (Elsevier)",
        "ISSN: 1618-8667",
        "Article type: Original Paper",
        "Word count (main text incl. references): see validation script",
        "Abstract word count: approximately 159 (limit 250)",
        "Tables and figures (main text): 6 (3 tables + 3 figures)",
        "Supplementary tables: 2 (Table S1–S2)",
        "Keywords: Greenspace; Mental health; Spatial epidemiology; Environmental epidemiology; Japan",
        "Open access: Subscription (no APC; hybrid journal, subscription route)",
    ]:
        _add_para(doc, line)
    doc.add_paragraph()
    _add_heading(doc, "Acknowledgements", level=2)
    _add_para(
        doc,
        "We thank the Ministry of Health, Labour and Welfare for providing access to "
        "the National Database of Health Insurance Claims (NDB) Open Data, and the "
        "Ministry of Land, Infrastructure, Transport and Tourism for providing land-use "
        "data used to construct greenspace indicators.",
    )
    doc.add_paragraph()
    _add_heading(doc, "Declaration of Competing Interests", level=2)
    _add_para(
        doc,
        "The authors declare that they have no known competing financial "
        "interests or personal relationships that could have appeared to "
        "influence the work reported in this paper.",
    )
    doc.add_paragraph()
    _add_heading(doc, "Funding", level=2)
    _add_para(
        doc,
        "This research did not receive any specific grant from funding agencies in the "
        "public, commercial, or not-for-profit sectors.",
    )
    doc.add_paragraph()
    _add_heading(doc, "Author Contributions (CRediT)", level=2)
    _add_para(
        doc,
        "Haruki Saito: Conceptualization, Data curation, Formal analysis, Investigation, "
        "Methodology, Software, Visualization, Writing – original draft, Writing – review "
        "and editing.",
    )
    _add_para(
        doc,
        "Tetsuya Ohira: Conceptualization, Supervision, Writing – review and editing.",
    )
    _add_para(doc, "All authors read and approved the final manuscript.")
    doc.add_paragraph()
    _add_heading(doc, "Data Availability (full URLs for editorial use)", level=2)
    _add_para(
        doc,
        "All data used in this study are publicly available (see anonymized manuscript Data "
        "availability statement). Analysis code and aggregate prefecture-level data (N = 47) "
        "are openly available at https://github.com/haruki00430/greenspace-mental-health-japan "
        "and https://doi.org/10.5281/zenodo.20986298.",
    )
    _save_aux_docx(doc, path)


def build_cover_letter(path: Path) -> None:
    doc = Document()
    _set_default_style(doc)
    _add_para(doc, "Date: July 7, 2026", bold=True)
    doc.add_paragraph()
    _add_para(doc, "To: The Editors, Urban Forestry & Urban Greening", bold=True)
    _add_para(
        doc,
        'Re: Submission of Original Paper — "Not All Environmental Indicators Travel: '
        'Lessons from Greenspace and Mental Health Service Use in Japan"',
        bold=True,
    )
    doc.add_paragraph()
    _add_para(doc, "Dear Editor,")
    doc.add_paragraph()
    _add_para(
        doc,
        "Problem addressed (<50 words): We ask whether prefecture-level administrative "
        "greenspace coverage—a widely used urban greening indicator—validly predicts "
        "psychiatric medication prescriptions across Japan's 47 prefectures after "
        "socioeconomic and spatial adjustment.",
    )
    doc.add_paragraph()
    _add_para(
        doc,
        "We submit our manuscript for consideration as an Original Paper in Urban "
        "Forestry & Urban Greening. Using nationwide NDB Open Data (FY 2023), national "
        "land-use statistics, and spatial regression models, we show that greenspace "
        "quantity does not predict mental health service use after adjustment, despite "
        "significant spatial clustering in both variables.",
    )
    doc.add_paragraph()
    _add_para(doc, "Unique contributions and prior submissions", bold=True)
    _add_para(
        doc,
        "This manuscript presents a proxy-validation design rather than a conventional "
        "greenspace-benefit study. It is the first to link MLIT L03-b greenspace metrics "
        "to psychiatric prescription volumes at the prefecture level with formal spatial "
        "econometric models and interaction tests. The same dataset and analysis code are "
        "publicly available on GitHub and Zenodo (DOI: 10.5281/zenodo.20986298).",
    )
    _add_para(
        doc,
        "The manuscript was previously submitted to Community Mental Health Journal "
        "(desk reject, 28 June 2026, no peer review) and International Journal of "
        "Environmental Health Research (desk reject, 6 July 2026, Manuscript ID "
        "CIJE-2026-0598, no peer review). It has not been published elsewhere and is "
        "not under consideration by any other journal.",
    )
    doc.add_paragraph()
    _add_para(doc, "Contribution to Urban Forestry & Urban Greening", bold=True)
    _add_para(
        doc,
        "This study contributes to the journal's scope on form, functions, and ecosystem "
        "services of urban and peri-urban vegetation by testing whether administrative "
        "greenspace quantity—a metric used in urban forestry and urban greening planning—"
        "travels as a valid indicator when linked to population mental health service use. "
        "The findings caution against treating land-cover greenspace ratios as direct mental "
        "health metrics and support complementing coverage indicators with access, quality, "
        "and use measures in urban green resource management.",
    )
    doc.add_paragraph()
    _add_para(doc, "Declarations", bold=True)
    _add_bullet(doc, "Ethics: Public aggregate data only; ethics approval not required.")
    _add_bullet(doc, "Competing interests: None declared.")
    _add_bullet(
        doc,
        "Funding: No specific grant received.",
    )
    _add_bullet(
        doc,
        "Data: Public NDB, MLIT, e-Stat; code at GitHub/Zenodo (see Data availability).",
    )
    _add_bullet(
        doc,
        "AI use: Disclosed in manuscript; figures not AI-generated.",
    )
    doc.add_paragraph()
    _add_para(doc, "We would be grateful if you would consider our manuscript for peer review.")
    doc.add_paragraph()
    _add_para(doc, "Sincerely,")
    doc.add_paragraph()
    _add_para(doc, "Haruki Saito, PhD")
    _add_para(
        doc,
        "Department of Epidemiology, Fukushima Medical University School of Medicine",
    )
    _add_para(doc, "1 Hikarigaoka, Fukushima-shi, Fukushima 960-1295, Japan")
    _add_para(doc, "m211039@fmu.ac.jp")
    _add_para(doc, "ORCID: 0009-0009-7890-6068")
    doc.add_paragraph()
    _add_para(doc, "On behalf of all authors.")
    _save_aux_docx(doc, path)


def build_highlights(path: Path) -> None:
    doc = Document()
    _set_default_style(doc)
    _add_heading(doc, "Highlights", level=1)
    _add_para(
        doc,
        "Urban Forestry & Urban Greening — 3 to 5 bullet points, max 85 characters each "
        "(including spaces).",
    )
    doc.add_paragraph()
    for item in HIGHLIGHTS:
        assert len(item) <= 85, f"Highlight too long ({len(item)} chars): {item}"
        _add_bullet(doc, item)
    _save_aux_docx(doc, path)


def build_coi_declaration(path: Path) -> None:
    doc = Document()
    _set_default_style(doc)
    _add_heading(doc, "Declaration of Competing Interest", level=1)
    _add_para(
        doc,
        "Manuscript title: Not All Environmental Indicators Travel: Lessons from "
        "Greenspace and Mental Health Service Use in Japan",
    )
    doc.add_paragraph()
    _add_para(
        doc,
        "The authors declare that they have no known competing financial interests or "
        "personal relationships that could have appeared to influence the work reported "
        "in this paper.",
    )
    doc.add_paragraph()
    _add_para(doc, "Haruki Saito — I have nothing to declare.")
    _add_para(doc, "Tetsuya Ohira — I have nothing to declare.")
    _save_aux_docx(doc, path)


def copy_figures() -> None:
    PKG.mkdir(parents=True, exist_ok=True)
    for dest_name, src_name in FIGURE_MAP.items():
        src = FIGURES_SRC / src_name
        if not src.exists():
            raise FileNotFoundError(f"Figure not found: {src}")
        shutil.copy2(src, PKG / dest_name)


def build_supplementary() -> None:
    if not SRC_SUPP.exists():
        raise FileNotFoundError(f"Supplementary source not found: {SRC_SUPP}")
    shutil.copy2(SRC_SUPP, SUPP_OUT)
    sanitize_docx_package(SUPP_OUT)


def write_readme() -> None:
    text = f"""# Urban Forestry & Urban Greening — Upload Order

**Date:** 2026-07-07
**Article type:** Original Paper
**Review:** Double anonymized peer review

## Editorial Manager upload order

| # | File | Item type |
|---|------|-----------|
| 1 | `TitlePage_UFUG_{DATE_TAG}.docx` | Title page (with authors) |
| 2 | `Manuscript_UFUG_anonymous_{DATE_TAG}.docx` | Anonymized manuscript |
| 3 | `CoverLetter_UFUG_{DATE_TAG}.docx` | Cover letter |
| 4 | `Highlights_UFUG_{DATE_TAG}.docx` | Highlights |
| 5 | `Declaration_of_Competing_Interest_UFUG_{DATE_TAG}.docx` | Declaration of competing interest |
| 6 | `Fig1.png` / `Fig2.png` / `Fig3.png` | Figures (separate files, ≥300 dpi) |
| 7 | `Supplementary_Tables_UFUG_{DATE_TAG}.docx` | Supplementary material |

## Source files (parent folder)

| File | Purpose |
|------|---------|
| `../Manuscript_UFUG.qmd` | Quarto source (Vancouver / Elsevier numbered refs) |
| `../Supplementary_Tables_UFUG.qmd` | Supplementary tables source |
| `../prepare_submission_UFUG.py` | Package builder |
| `../vancouver.csl` | Reference style |

## Key journal requirements

- Abstract ≤250 words; Keywords 1–7
- Original Paper ≤8000 words incl. references; ≤10 tables/figures
- Double-spaced manuscript with continuous line numbering
- Separate title page and anonymized manuscript
- Highlights: 3–5 bullets, ≤85 characters each
"""
    (PKG / "README_UPLOAD_ORDER.md").write_text(text, encoding="utf-8")


def write_workflow() -> None:
    text = f"""# UFUG 投稿ワークフロー・チェックリスト

**論文:** Not All Environmental Indicators Travel: Lessons from Greenspace and Mental Health Service Use in Japan
**投稿先:** Urban Forestry & Urban Greening (Elsevier)
**前投稿:** CMHJ desk reject (2026-06-28); IJEHR desk reject (2026-07-06, CIJE-2026-0598)
**パッケージ作成日:** 2026-07-07

---

## 1. ジャーナル基本情報

| 項目 | 内容 |
|------|------|
| ジャーナル | Urban Forestry & Urban Greening |
| 出版社 | Elsevier |
| ISSN | 1618-8667 |
| 投稿システム | Editorial Manager |
| 審査方式 | **Double anonymized peer review** |
| 引用スタイル | **Vancouver (numbered, Elsevier default)** |
| 論文種別 | Original Paper |
| 語数上限 | **8,000 words incl. references** + ≤10 tables/figures |
| Abstract | ≤**250** words |
| Keywords | **1–7** |
| Highlights | **3–5** bullets, ≤**85** chars each |
| Open access | Hybrid — **subscription route (no APC)** |

---

## 2. IJEHR からの主な変更点

| 項目 | IJEHR | UFUG |
|------|-------|------|
| 引用 | CSE | Vancouver (numbered) |
| 審査 | Single anonymous | **Double anonymized** |
| 原稿構成 | 著者付き統合 | **Title page + Anonymous manuscript** |
| 行間 | 単行 | **Double-spaced + line numbering** |
| Highlights | なし | **必須**（別ファイル） |
| Cover letter | 一般形式 | **<50語 problem + UFUG contribution 段落** |
| Introduction framing | Environmental epidemiology | **同一英文**（IJEHR 版と一致） |

---

## 3. 投稿ファイル一覧

| ファイル | 用途 | 状態 |
|---------|------|------|
| `TitlePage_UFUG_{DATE_TAG}.docx` | タイトルページ（著者・謝辞・CRediT） | ✅ |
| `Manuscript_UFUG_anonymous_{DATE_TAG}.docx` | **匿名原稿** | ✅ |
| `CoverLetter_UFUG_{DATE_TAG}.docx` | カバーレター | ✅ |
| `Highlights_UFUG_{DATE_TAG}.docx` | Highlights | ✅ |
| `Declaration_of_Competing_Interest_UFUG_{DATE_TAG}.docx` | 利益相反宣言 | ✅ |
| `Supplementary_Tables_UFUG_{DATE_TAG}.docx` | 補足表 S1–S2 | ✅ |
| `Fig1.png` / `Fig2.png` / `Fig3.png` | 図 1–3 | ✅ |

---

## 4. 投稿前チェックリスト

- [ ] Title page と anonymous manuscript が**別ファイル**
- [ ] Anonymous manuscript に著者名・謝辞・所属なし
- [ ] Abstract ≤250 words
- [ ] Keywords 5 語
- [ ] Highlights 各 ≤85 characters
- [ ] 倍行間 + 行番号（匿名原稿）
- [ ] 図は PNG 別添付（原稿内はキャプションのみ）
- [ ] Data availability + AI declaration（匿名原稿内、References 前）
- [ ] 前投稿（CMHJ, IJEHR）を Cover letter に記載
- [ ] Editorial Manager: Open Access = **No**

---

## 5. 投稿後記録

| 項目 | 記録 |
|------|------|
| 投稿日時 | |
| Manuscript ID | |
| 判定 | |
"""
    (PKG / f"UFUG_Submission_Workflow_{DATE_TAG}.md").write_text(text, encoding="utf-8")


def main() -> None:
    PKG.mkdir(parents=True, exist_ok=True)

    if not SRC_MS.exists():
        print("Rendering Quarto sources...")
        render_quarto()

    if not SRC_MS.exists():
        raise FileNotFoundError(f"Manuscript source not found: {SRC_MS}")

    format_anonymous_manuscript(SRC_MS, MANUSCRIPT_OUT)
    build_supplementary()
    build_title_page(TITLE_OUT)
    build_cover_letter(COVER_OUT)
    build_highlights(HIGHLIGHTS_OUT)
    build_coi_declaration(COI_OUT)
    copy_figures()
    write_readme()
    write_workflow()

    print("UFUG submission package created:")
    for p in sorted(PKG.glob("*")):
        if p.is_file() and p.suffix in {".docx", ".png", ".md"}:
            print(f"  {p.name}")


if __name__ == "__main__":
    main()
