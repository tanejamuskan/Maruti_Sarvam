from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches

from deck_style import (BLACK, BLUE, CYAN, GREY_BOX, GREY_RULE, GREY_TXT, LEFT, NAVY, RIGHT,
                        TINT, WHITE, blank_slide, footer, notes, rect, section_header,
                        shape_text, textbox, title, write)

WAVE_COLOR = {1: NAVY, 2: BLUE, 3: CYAN}

# name, ease (0 to 10), value (0 to 10), wave, label side
USE_CASES = [
    ("Lead callback", 8.0, 8.8, 1, "left"),
    ("Service booking and reminders", 8.6, 7.9, 1, "left"),
    ("Call analytics", 9.1, 6.4, 1, "left"),
    ("Dealer copilot", 6.4, 6.9, 2, "left"),
    ("Voice troubleshooting", 6.2, 5.2, 2, "left"),
    ("Supplier document AI", 5.2, 4.4, 2, "right"),
    ("Knowledge assistant", 7.4, 3.0, 2, "left"),
    ("Quality insights", 2.6, 7.6, 3, "right"),
    ("Demand signals", 2.4, 6.1, 3, "right"),
    ("Shop floor assistant", 2.2, 3.7, 3, "right"),
]

WAVES = [
    (1, "Wave 1: quick wins", "0 to 6 months",
     "Lead callback, service booking and reminders, call analytics",
     "**Why first:** directly linked to revenue, built on data Maruti already holds, low risk "
     "with people in the loop, results within weeks",
     "**Gate:** higher test drive and service conversion proven in 2 to 3 pilot regions"),
    (2, "Wave 2: scale to dealers", "6 to 12 months",
     "Dealer copilot, voice troubleshooting, supplier document AI, knowledge assistant",
     "**Why next:** reuses the Wave 1 voice platform and knowledge base; needs dealer and "
     "document system integration",
     "**Gate:** adoption by dealer staff and lower cost per call and per document"),
    (3, "Wave 3: transform operations", "12 to 24 months",
     "Quality insights, shop floor assistant, demand signals, models tuned on Maruti data",
     "**Why later:** high value but needs plant and supply data integration and "
     "Maruti-specific model training",
     "**Gate:** measurable cut in defects and planning error"),
]

MX, MY, MW, MH = LEFT + 0.35, 2.15, 5.75, 3.95


def arrow(slide, x1, y1, x2, y2):
    ln = slide.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    ln.line.color.rgb = GREY_TXT
    ln.line.width = Inches(0.015)
    tail = ln.line._get_or_add_ln().makeelement(qn("a:tailEnd"), {"type": "triangle"})
    ln.line._get_or_add_ln().append(tail)
    return ln


def matrix(s):
    section_header(s, LEFT, 1.68, 6.1, "Value and ease of the ten use cases")
    hw, hh = MW / 2, MH / 2
    quads = [
        (MX + hw, MY, TINT, "Quick wins: start now", PP_ALIGN.RIGHT),
        (MX, MY, GREY_BOX, "Strategic bets: build foundations first", PP_ALIGN.LEFT),
        (MX + hw, MY + hh, GREY_BOX, "Fast followers", PP_ALIGN.RIGHT),
        (MX, MY + hh, WHITE, "Later or opportunistic", PP_ALIGN.LEFT),
    ]
    for x, y, fill, label, align in quads:
        rect(s, x, y, hw, hh, fill, line=GREY_RULE)
        ly = y + 0.05 if y == MY else y + hh - 0.27
        _, tf = textbox(s, x + 0.08, ly, hw - 0.16, 0.22)
        write(tf, [label], size=10, color=NAVY if fill == TINT else GREY_TXT, bold_all=True,
              after=0, align=align)

    arrow(s, MX, MY + MH, MX + MW + 0.1, MY + MH)
    arrow(s, MX, MY + MH, MX, MY - 0.1)
    _, tf = textbox(s, MX, MY + MH + 0.04, MW, 0.22)
    write(tf, ["**Ease of implementation** (data ready, integration effort, risk)"], size=10,
          color=GREY_TXT, after=0, align=PP_ALIGN.CENTER)
    yl, tf = textbox(s, LEFT - 0.05, MY, 0.3, MH, anchor=MSO_ANCHOR.MIDDLE)
    write(tf, ["**Value to Maruti** (revenue, cost, customer)"], size=10, color=GREY_TXT,
          after=0, align=PP_ALIGN.CENTER)
    tf._txBody.find(qn("a:bodyPr")).set("vert", "vert270")

    d = 0.3
    for name, ease, value, wave, side in USE_CASES:
        cx = MX + MW * ease / 10
        cy = MY + MH * (1 - value / 10)
        dot = rect(s, cx - d / 2, cy - d / 2, d, d, WAVE_COLOR[wave], line=WHITE,
                   shape=MSO_SHAPE.OVAL)
        shape_text(dot, [str(wave)], size=10, bold_all=True, margin=0)
        lw = 1.9
        lx = cx - d / 2 - 0.05 - lw if side == "left" else cx + d / 2 + 0.05
        _, tf = textbox(s, lx, cy - 0.11, lw, 0.22, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [name], size=10, color=BLACK, after=0,
              align=PP_ALIGN.RIGHT if side == "left" else PP_ALIGN.LEFT)


def wave_cards(s):
    x0 = 7.15
    w = RIGHT - x0
    section_header(s, x0, 1.68, w, "Three waves, each unlocked by results from the last")
    y = 2.2
    card_h = 1.33
    for wave, name, timing, cases, why, gate in WAVES:
        band = rect(s, x0, y, w, 0.3, WAVE_COLOR[wave])
        shape_text(band, [f"**{name}**"], size=11, align=PP_ALIGN.LEFT, margin=0.08)
        _, tf = textbox(s, x0 + w - 1.6, y, 1.52, 0.3, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [timing], size=10, color=WHITE, after=0, align=PP_ALIGN.RIGHT)
        rect(s, x0, y + 0.3, w, card_h - 0.3, GREY_BOX)
        _, tf = textbox(s, x0 + 0.1, y + 0.36, w - 0.2, card_h - 0.4)
        write(tf, [f"**{cases}**", why, gate], size=10, color=BLACK, after=2)
        y += card_h + 0.1


def build(prs, page=3):
    s = blank_slide(prs)
    title(s, "Start with three revenue-linked use cases that show results within 6 months, "
             "then scale to dealers and operations", tag="PRELIMINARY; FOR DISCUSSION")
    matrix(s)
    wave_cards(s)

    found = rect(s, LEFT, 6.42, RIGHT - LEFT, 0.34, NAVY)
    shape_text(found, ["**Built once in Wave 1, reused by every later wave:** Sarvam voice "
                       "platform, Maruti knowledge base, CRM and dealer system links, quality "
                       "checks and governance"], size=10, align=PP_ALIGN.LEFT, margin=0.1)

    footer(s, "Source: Team analysis",
           note="Note: Positions are a relative team assessment for discussion; slide 4 "
                "quantifies Wave 1 value",
           page=page)

    notes(s, "\n".join([
        "Value combines the revenue, cost and customer impact shown on slide 2. Ease combines "
        "data readiness (does Maruti already hold the data?), integration effort (CRM, dealer "
        "management and plant systems) and risk (customer facing errors, safety).",
        "Wave 1 rationale: lead and service records, service due dates and call recordings "
        "already exist; the agents can run with human hand-off; and outcomes (test drives "
        "booked, services booked, complaints detected) are measurable within weeks.",
        "Knowledge assistant is easy but lower value, so it rides on the Wave 2 knowledge base "
        "rather than leading.",
        "Wave 3 includes training models on Maruti's own data (e.g., service records, defect "
        "logs) once Waves 1 and 2 have produced clean, labelled data.",
    ]))
    return s


if __name__ == "__main__":
    from deck_style import new_deck
    prs = new_deck()
    build(prs)
    prs.save("out/Maruti_Sarvam_page3_sequencing.pptx")
