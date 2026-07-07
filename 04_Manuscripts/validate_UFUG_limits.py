# -*- coding: utf-8 -*-
"""UFUG 投稿規定の語数・件数を検証する。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document

ROOT = Path(__file__).parent
PKG = ROOT / "submission_package_UFUG"
DATE_TAG = "20260707"
MS = PKG / f"Manuscript_UFUG_anonymous_{DATE_TAG}.docx"
HIGHLIGHTS = PKG / f"Highlights_UFUG_{DATE_TAG}.docx"

LIMITS = {
    "abstract_max": 250,
    "original_paper_words_max": 8000,
    "tables_figures_max": 10,
    "keywords_max": 7,
    "highlights_max_chars": 85,
    "highlights_count_min": 3,
    "highlights_count_max": 5,
}

AI_DECLARATION_SECTION = (
    "Declaration of generative AI and AI-assisted technologies "
    "in the manuscript preparation process"
)

SECTION_HEADINGS = {
    "Abstract",
    "Introduction",
    "Materials and methods",
    "Results",
    "Discussion",
    "Conclusions",
    "Data availability statement",
    AI_DECLARATION_SECTION,
    "References",
    "Tables and Figures",
}


def word_count(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text))


def extract_sections(doc: Document) -> dict[str, str]:
    texts = [p.text.strip() for p in doc.paragraphs]
    sections: dict[str, list[str]] = {}
    current = "_preamble"
    sections[current] = []
    for t in texts:
        if t in SECTION_HEADINGS:
            current = t
            sections.setdefault(current, [])
            continue
        if t:
            sections.setdefault(current, []).append(t)
    return {k: " ".join(v) for k, v in sections.items()}


def main() -> int:
    if not MS.exists():
        print(f"Missing: {MS}")
        return 1

    doc = Document(str(MS))
    sections = extract_sections(doc)
    abstract = sections.get("Abstract", "")
    abs_wc = word_count(abstract)

    full_text = " ".join(p.text for p in doc.paragraphs if p.text.strip())
    total_wc = word_count(full_text)

    table_count = sum(
        1
        for p in doc.paragraphs
        if re.match(r"^Table \d+\.", p.text.strip())
    )
    figure_count = sum(
        1
        for p in doc.paragraphs
        if re.match(r"^Fig\. \d+\.", p.text.strip())
    )

    paragraphs = (p.text for p in doc.paragraphs)
    keywords_line = next(
        (t for t in paragraphs if t.startswith("Keywords:")),
        "",
    )
    keywords = [
        k.strip()
        for k in keywords_line.replace("Keywords:", "").split(";")
        if k.strip()
    ]

    hl_doc = Document(str(HIGHLIGHTS))
    bullets = [
        p.text.strip()
        for p in hl_doc.paragraphs
        if p.text.strip() and not p.text.startswith("Urban Forestry")
        and p.text.strip() != "Highlights"
    ]

    checks = [
        ("Abstract words", abs_wc, LIMITS["abstract_max"], "<="),
        (
            "Total words (incl. refs)",
            total_wc,
            LIMITS["original_paper_words_max"],
            "<=",
        ),
        ("Tables (captions)", table_count, 3, "=="),
        ("Figures (captions)", figure_count, 3, "=="),
        (
            "Tables+Figures",
            table_count + figure_count,
            LIMITS["tables_figures_max"],
            "<=",
        ),
        ("Keywords count", len(keywords), LIMITS["keywords_max"], "<="),
        (
            "Highlights count",
            len(bullets),
            LIMITS["highlights_count_max"],
            "<=",
        ),
    ]

    print("=== UFUG Validation ===")
    ok = True
    for name, val, limit, op in checks:
        if op == "<=":
            passed = val <= limit
        else:
            passed = val == limit
        status = "OK" if passed else "FAIL"
        print(f"[{status}] {name}: {val} (limit {op} {limit})")
        ok = ok and passed

    for i, b in enumerate(bullets, 1):
        n = len(b)
        passed = n <= LIMITS["highlights_max_chars"]
        status = "OK" if passed else "FAIL"
        print(f"[{status}] Highlight {i} length: {n} chars - {b}")
        ok = ok and passed

    id_tokens = ["Haruki", "Saito", "Ohira", "fmu.ac.jp", "haruki00430"]
    for token in id_tokens:
        found = token.lower() in full_text.lower()
        status = "FAIL" if found else "OK"
        print(f"[{status}] Anonymous check - '{token}' absent: {not found}")
        ok = ok and not found

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
