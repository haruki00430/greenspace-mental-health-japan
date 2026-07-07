# -*- coding: utf-8 -*-
"""IJEHR vs UFUG 本文一致検証（投稿規定上の差分のみ許容）。"""
import difflib
from pathlib import Path

ROOT = Path(__file__).parent
ijehr = (ROOT / "Manuscript_IJEHR.qmd").read_text(encoding="utf-8")
ufug = (ROOT / "Manuscript_UFUG.qmd").read_text(encoding="utf-8")

SKIP_SECTIONS = {
    "Title Page",
    "Acknowledgements",
    "Disclosure statement",
    "Funding",
    "Authors' contributions",
}


def extract_body(text: str) -> list[str]:
    lines = text.splitlines()
    body: list[str] = []
    in_yaml = False
    yaml_done = False
    skip_until_next_h1 = False

    for line in lines:
        if not yaml_done:
            if line.strip() == "---":
                in_yaml = not in_yaml
                if not in_yaml:
                    yaml_done = True
                continue
            continue

        if line.startswith("# "):
            title = line[2:].strip()
            skip_until_next_h1 = title in SKIP_SECTIONS
            if not skip_until_next_h1:
                body.append(line)
            continue

        if not skip_until_next_h1:
            body.append(line)

    return body


def is_allowed_line(content: str) -> bool:
    if not content.strip():
        return True
    zenodo_only = (
        "doi.org/10.5281/zenodo.20986298" in content
        and "github.com" not in content
    )
    if zenodo_only:
        return True
    if content.startswith("Choropleth map") or content.startswith(
        "LISA cluster map"
    ):
        return True
    if content.startswith("![Choropleth") or content.startswith("![LISA"):
        return True
    if "github.com/haruki00430" in content:
        return True
    return False


def main() -> int:
    diff = list(
        difflib.unified_diff(
            extract_body(ijehr),
            extract_body(ufug),
            fromfile="IJEHR",
            tofile="UFUG",
            lineterm="",
            n=0,
        )
    )

    substantive = []
    for ln in diff:
        if not ln.startswith(("+", "-")) or ln.startswith(("+++", "---")):
            continue
        if not is_allowed_line(ln[1:]):
            substantive.append(ln)

    if substantive:
        print("FAIL: substantive body differences remain:")
        for ln in substantive:
            print(ln)
        return 1

    print(
        "OK: UFUG body matches IJEHR "
        "(allowed diffs only: Zenodo-only data URL, figure caption format)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
