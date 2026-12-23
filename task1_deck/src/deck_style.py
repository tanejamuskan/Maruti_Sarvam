"""Shared visual system for the Maruti x Sarvam board pages."""
import re

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

NAVY = RGBColor(0x06, 0x1E, 0x79)
BLUE = RGBColor(0x22, 0x51, 0xFF)
CYAN = RGBColor(0x00, 0xA9, 0xF4)
TINT = RGBColor(0xE8, 0xEE, 0xFF)
GREY_TXT = RGBColor(0x59, 0x59, 0x59)
GREY_MID = RGBColor(0x7F, 0x7F, 0x7F)
GREY_RULE = RGBColor(0xD9, 0xD9, 0xD9)
GREY_BOX = RGBColor(0xF2, 0xF2, 0xF2)
BLACK = RGBColor(0x1A, 0x1A, 0x1A)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

LEFT = 0.61
RIGHT = 12.73
WIDTH = RIGHT - LEFT

_BOLD = re.compile(r"\*\*(.+?)\*\*")


def new_deck():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def blank_slide(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def _runs(paragraph, text, size, color, font="Arial", bold_all=False, italic=False):
    parts = _BOLD.split(text)
    for i, part in enumerate(parts):
        if not part:
            continue
        run = paragraph.add_run()
        run.text = part
        f = run.font
        f.name = font
        f.size = Pt(size)
        f.bold = bold_all or (i % 2 == 1)
        f.italic = italic
        f.color.rgb = color


def _spacing(paragraph, after=3, line=1.0):
    paragraph.space_after = Pt(after)
    paragraph.space_before = Pt(0)
    paragraph.line_spacing = line


def _bullet(paragraph, level=0, char="\u2022"):
    pPr = paragraph._p.get_or_add_pPr()
    pPr.set("marL", str(Emu(Inches(0.16 + 0.2 * level))))
    pPr.set("indent", str(-Emu(Inches(0.16))))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    bu = pPr.makeelement(qn("a:buChar"), {"char": char})
    pPr.append(bu)


def textbox(slide, x, y, w, h, margin=0.0, anchor=MSO_ANCHOR.TOP, wrap=True):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    return tb, tf


def write(tf, lines, size=11, color=BLACK, font="Arial", bullets=False, after=3,
          align=PP_ALIGN.LEFT, bold_all=False, italic=False, line=1.0):
    """Write lines into a text frame. A line can be a str or (str, level)."""
    first = True
    for item in lines:
        text, level = (item, 0) if isinstance(item, str) else item
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        _runs(p, text, size, color, font, bold_all=bold_all, italic=italic)
        _spacing(p, after=after, line=line)
        p.alignment = align
        if bullets:
            _bullet(p, level)
    return tf


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, line_w=0.75):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    style = s._element.find(qn("p:style"))
    if style is not None:
        s._element.remove(style)
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    return s


def hline(slide, x, y, w, color=GREY_RULE, weight=1.0):
    ln = slide.shapes.add_connector(1, Inches(x), Inches(y), Inches(x + w), Inches(y))
    ln.line.color.rgb = color
    ln.line.width = Pt(weight)
    return ln


def vline(slide, x, y, h, color=GREY_RULE, weight=0.75):
    ln = slide.shapes.add_connector(1, Inches(x), Inches(y), Inches(x), Inches(y + h))
    ln.line.color.rgb = color
    ln.line.width = Pt(weight)
    return ln


def shape_text(shape, lines, size=11, color=WHITE, bold_all=False, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE, margin=0.05, after=0):
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for side in ("left", "right", "top", "bottom"):
        setattr(tf, f"margin_{side}", Inches(margin))
    write(tf, lines, size=size, color=color, bold_all=bold_all, align=align, after=after)
    return shape


def title(slide, text, tag=None):
    _, tf = textbox(slide, LEFT, 0.32, WIDTH, 0.95, anchor=MSO_ANCHOR.TOP)
    write(tf, [text], size=25, color=NAVY, font="Georgia", bold_all=True, after=0, line=0.95)
    if tag:
        _, tf = textbox(slide, LEFT, 1.33, 6, 0.25)
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = tag
        r.font.name = "Arial"
        r.font.size = Pt(9)
        r.font.bold = True
        r.font.underline = True
        r.font.color.rgb = GREY_TXT


def section_header(slide, x, y, w, text, size=14, color=BLACK):
    _, tf = textbox(slide, x, y, w, 0.3)
    write(tf, [text], size=size, color=color, bold_all=True, after=0)
    hline(slide, x, y + 0.36, w, color=BLACK, weight=1.0)


def footer(slide, source, note=None, page=None):
    y = 6.93
    if note:
        _, tf = textbox(slide, LEFT, y - 0.17, WIDTH - 0.6, 0.17)
        write(tf, [note], size=8, color=GREY_TXT, after=0)
    _, tf = textbox(slide, LEFT, y, WIDTH - 0.6, 0.3)
    write(tf, [source], size=8, color=GREY_TXT, after=0)
    if page is not None:
        _, tf = textbox(slide, RIGHT - 0.4, 7.1, 0.4, 0.2)
        write(tf, [str(page)], size=8, color=GREY_TXT, align=PP_ALIGN.RIGHT, after=0)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text
