"""Lint a .pptx for McKinsey house-style violations.

Usage: python check_text.py deck.pptx
Flags: em/en dashes, spaced hyphens used as dashes, arrows and symbols,
emoji, banned hype words, and body text below 10pt. Checks slide text,
tables and speaker notes. Exit code 1 if any issue is found.
"""
import re
import sys

from pptx import Presentation
from pptx.util import Pt

DASH = re.compile(r"[\u2014\u2013]")
SPACED_HYPHEN = re.compile(r"\S\s-\s\S")
SYMBOLS = re.compile(r"[\u2190-\u21FF\u2713\u2714\u2705]|=>|->")
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
BANNED = re.compile(
    r"\b(delve|game[- ]changer|game[- ]changing|cutting[- ]edge|best[- ]in[- ]class|"
    r"world[- ]class|holistic|seamless(ly)?|unlock(s|ing)?|in today's fast[- ]paced|"
    r"it is important to note|take over|clunky|swamp|done by hand)\b",
    re.IGNORECASE,
)
SMALL_OK = re.compile(r"^\s*(source|note|footnote|\d+\s)", re.IGNORECASE)


def iter_text_frames(shapes):
    for shp in shapes:
        if shp.shape_type == 6:  # group
            yield from iter_text_frames(shp.shapes)
        if shp.has_text_frame:
            yield shp.name, shp.text_frame
        if getattr(shp, "has_table", False) and shp.has_table:
            for r, row in enumerate(shp.table.rows):
                for c, cell in enumerate(row.cells):
                    yield f"{shp.name}[{r},{c}]", cell.text_frame


def check_para(where, para, issues, check_size=True):
    text = "".join(run.text for run in para.runs)
    if not text.strip():
        return
    for label, rx in [("dash", DASH), ("spaced hyphen", SPACED_HYPHEN),
                      ("symbol/arrow", SYMBOLS), ("emoji", EMOJI), ("banned word", BANNED)]:
        m = rx.search(text)
        if m:
            issues.append(f"{where}: {label} '{m.group(0)}' in: {text[:90]}")
    if check_size and not SMALL_OK.match(text):
        for run in para.runs:
            if run.font.size is not None and run.font.size < Pt(10) and run.text.strip():
                issues.append(f"{where}: {run.font.size.pt:.0f}pt text: {text[:90]}")
                break


def main(path):
    prs = Presentation(path)
    issues = []
    for i, slide in enumerate(prs.slides, 1):
        for name, tf in iter_text_frames(slide.shapes):
            for para in tf.paragraphs:
                check_para(f"Slide {i} / {name}", para, issues)
        if slide.has_notes_slide:
            for para in slide.notes_slide.notes_text_frame.paragraphs:
                check_para(f"Slide {i} / notes", para, issues, check_size=False)
    for line in issues:
        print(line)
    print(f"\n{len(issues)} issue(s) found in {path}")
    return 1 if issues else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
