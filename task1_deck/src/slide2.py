from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn

from deck_style import (BLACK, BLUE, CYAN, GREY_BOX, GREY_RULE, GREY_TXT, LEFT, NAVY, RIGHT,
                        TINT, WHITE, blank_slide, footer, hline, notes, rect, shape_text,
                        textbox, title, write)
from visuals import add_harvey

WAVE_COLOR = {1: NAVY, 2: BLUE, 3: CYAN}

# theme, function, use case name, what it does, pain solved, mode, (revenue, cost, customer), wave
ROWS = [
    ("Grow revenue", "Sales", "Lead callback voice agent",
     "Calls every web and dealer lead within 5 minutes and books a test drive",
     "Leads wait hours for a call back and many go cold or to a competitor",
     "Voice", (4, 1, 3), 1),
    ("Grow revenue", "Dealer network", "Sales copilot for dealer staff",
     "Answers prices, offers and model comparisons in the salesperson's language",
     "New sales staff are unsure of variants, offers and finance schemes",
     "Chat", (3, 1, 2), 2),
    ("Serve customers", "After-sales and service", "Service reminder and booking agent",
     "Calls owners when service is due and books the nearest workshop",
     "Owners delay service after the free services end and drift to local garages",
     "Voice", (3, 2, 2), 1),
    ("Serve customers", "After-sales and service", "Voice troubleshooting",
     "Guides owners through common faults by phone and books a visit if needed",
     "Simple issues (e.g., warning lights, AC) fill call centres and workshop bays",
     "Voice", (1, 3, 3), 2),
    ("Serve customers", "Customer experience", "Call analytics in every language",
     "Analyses every call centre and dealer call for sentiment and complaints",
     "Only a small sample of calls is reviewed, so recurring issues surface late",
     "Analytics", (1, 2, 4), 1),
    ("Run operations", "Manufacturing", "Quality and maintenance insights",
     "Turns defect reports and maintenance logs into root causes and early alerts",
     "Free text logs in mixed Hindi and English are hard to analyse at scale",
     "Documents", (0, 4, 1), 3),
    ("Run operations", "Manufacturing", "Shop floor voice assistant",
     "Lets operators ask for work instructions and log issues by voice in Hindi",
     "Operators cannot type at the line, and manuals are mostly in English",
     "Voice", (0, 3, 0), 3),
    ("Run operations", "Supply chain", "Supplier document AI",
     "Reads invoices, delivery notes and warranty claims and checks them against orders",
     "Manual checks of high document volumes slow payments and miss errors",
     "Documents", (0, 4, 1), 2),
    ("Run operations", "Supply chain", "Demand signal summaries",
     "Summarizes enquiries, dealer feedback and regional news into demand signals",
     "Planners see shifts in regional demand late",
     "Analytics", (2, 2, 0), 3),
    ("Enable people", "Internal productivity", "Internal knowledge assistant",
     "Answers employee questions on HR, policies and technical manuals",
     "Staff spend time searching across portals and long documents",
     "Chat", (0, 2, 0), 2),
]

# column x positions and widths (inches)
X_FUNC, W_FUNC = LEFT, 1.45
X_UC, W_UC = X_FUNC + W_FUNC + 0.12, 3.85
X_PAIN, W_PAIN = X_UC + W_UC + 0.15, 3.1
X_MODE, W_MODE = X_PAIN + W_PAIN + 0.12, 0.9
X_VAL = X_MODE + W_MODE + 0.1
W_VAL = 0.6
X_WAVE = X_VAL + 3 * W_VAL + 0.06
W_WAVE = RIGHT - X_WAVE

HEAD_Y = 1.72
ROW_Y0 = 2.2
ROW_H = 0.43
GROUP_GAP = 0.07


def vertical_text(shape):
    shape.text_frame._txBody.find(qn("a:bodyPr")).set("vert", "vert270")


def header(s):
    cols = [
        (X_FUNC, W_FUNC, "Function", PP_ALIGN.LEFT),
        (X_UC, W_UC, "Use case", PP_ALIGN.LEFT),
        (X_PAIN, W_PAIN, "Pain solved", PP_ALIGN.LEFT),
        (X_MODE - 0.1, W_MODE + 0.2, "How it works", PP_ALIGN.CENTER),
        (X_VAL, 3 * W_VAL, "Value driven", PP_ALIGN.CENTER),
        (X_WAVE, W_WAVE, "Wave", PP_ALIGN.CENTER),
    ]
    for x, w, text, align in cols:
        _, tf = textbox(s, x, HEAD_Y, w, 0.22, anchor=MSO_ANCHOR.BOTTOM, wrap=text != "Wave")
        write(tf, [text], size=11, color=BLACK, bold_all=True, after=0, align=align)
    for k, lab in enumerate(("Revenue", "Cost", "Customer")):
        _, tf = textbox(s, X_VAL + k * W_VAL - 0.05, HEAD_Y + 0.24, W_VAL + 0.1, 0.18)
        write(tf, [lab], size=10, color=GREY_TXT, after=0, align=PP_ALIGN.CENTER)
    hline(s, LEFT, ROW_Y0 - 0.06, RIGHT - LEFT, color=BLACK, weight=1.0)


def mode_pill(s, x, y, mode):
    fill = {"Voice": BLUE, "Chat": TINT, "Documents": GREY_BOX, "Analytics": TINT}[mode]
    color = WHITE if mode == "Voice" else NAVY
    pill = rect(s, x, y, W_MODE, 0.24, fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    shape_text(pill, [mode], size=10, color=color, bold_all=True, margin=0.01)


def legend(s):
    y = 1.34
    x = RIGHT - 7.75
    _, tf = textbox(s, x, y, 1.0, 0.22)
    write(tf, ["Value driven:"], size=10, color=GREY_TXT, bold_all=True, after=0)
    cx = x + 1.0
    for lvl, lab in ((4, "High"), (2, "Medium"), (0, "Low or none")):
        add_harvey(s, lvl, cx, y + 0.02, size=0.18)
        _, tf = textbox(s, cx + 0.22, y, 0.95, 0.22)
        write(tf, [lab], size=10, color=GREY_TXT, after=0)
        cx += 0.22 + (0.42 if lab == "High" else 0.62 if lab == "Medium" else 0.95)
    cx += 0.15
    _, tf = textbox(s, cx, y, 0.5, 0.22)
    write(tf, ["Wave:"], size=10, color=GREY_TXT, bold_all=True, after=0)
    cx += 0.46
    for wave, lab in ((1, "0 to 6 mo"), (2, "6 to 12 mo"), (3, "12 to 24 mo")):
        c = rect(s, cx, y + 0.01, 0.2, 0.2, WAVE_COLOR[wave], shape=MSO_SHAPE.OVAL)
        shape_text(c, [str(wave)], size=10, bold_all=True, margin=0)
        _, tf = textbox(s, cx + 0.24, y, 0.95, 0.22)
        write(tf, [lab], size=10, color=GREY_TXT, after=0)
        cx += 1.12


def build(prs, page=2):
    s = blank_slide(prs)
    title(s, "Ten AI use cases span the value chain from first enquiry to shop floor; seven "
             "depend on Indian language voice or text", tag="PRELIMINARY; FOR DISCUSSION")
    legend(s)
    header(s)

    y = ROW_Y0
    positions = []
    prev_theme = None
    for row in ROWS:
        if prev_theme and row[0] != prev_theme:
            y += GROUP_GAP
        positions.append(y)
        prev_theme = row[0]
        y += ROW_H

    # theme bars and merged function cells
    def spans(key):
        out, start = [], 0
        for i in range(1, len(ROWS) + 1):
            if i == len(ROWS) or key(ROWS[i]) != key(ROWS[start]):
                out.append((start, i - 1))
                start = i
        return out

    for a, b in spans(lambda r: (r[0], r[1])):
        top, bottom = positions[a], positions[b] + ROW_H - 0.05
        cell = rect(s, X_FUNC, top, W_FUNC, bottom - top, GREY_BOX)
        shape_text(cell, [ROWS[a][1]], size=10, color=NAVY, bold_all=True,
                   align=PP_ALIGN.LEFT, margin=0.08)

    for i, (theme, func, name, does, pain, mode, vals, wave) in enumerate(ROWS):
        ry = positions[i]
        _, tf = textbox(s, X_UC, ry, W_UC, ROW_H - 0.05, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [f"**{name}:** {does}"], size=10, after=0)
        _, tf = textbox(s, X_PAIN, ry, W_PAIN, ROW_H - 0.05, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [pain], size=10, color=BLACK, after=0)
        mode_pill(s, X_MODE, ry + (ROW_H - 0.05 - 0.24) / 2, mode)
        for k, v in enumerate(vals):
            add_harvey(s, v, X_VAL + k * W_VAL + (W_VAL - 0.24) / 2,
                       ry + (ROW_H - 0.05 - 0.24) / 2, size=0.24)
        c = rect(s, X_WAVE + (W_WAVE - 0.28) / 2, ry + (ROW_H - 0.05 - 0.28) / 2, 0.28, 0.28,
                 WAVE_COLOR[wave], shape=MSO_SHAPE.OVAL)
        shape_text(c, [str(wave)], size=10, bold_all=True, margin=0)
        nxt = positions[i + 1] if i + 1 < len(ROWS) else None
        if nxt is not None and ROWS[i + 1][0] == theme:
            hline(s, X_UC, ry + ROW_H - 0.025, RIGHT - X_UC, color=GREY_RULE, weight=0.5)

    footer(s,
           "Source: Sarvam product documentation; team analysis",
           note="Note: Harvey balls show the relative size of the main value each use case drives "
                "(team assessment); slide 4 quantifies Wave 1",
           page=page)

    notes(s, "\n".join([
        "Use cases and waves follow the agreed storyline. Pain points are team hypotheses to "
        "validate with Maruti's sales, service and plant teams; no client data has been used.",
        "Indian language dependence (seven of ten): lead callback, dealer copilot, service "
        "reminders and booking, voice troubleshooting, call analytics, shop floor voice "
        "assistant and the internal knowledge assistant all serve users who speak Hindi or a "
        "regional language. Document AI and demand signals also benefit from Indian language "
        "support for handwritten or regional documents.",
        "Harvey balls are relative (full means the largest lever among the ten), not absolute.",
    ]))
    return s


if __name__ == "__main__":
    from deck_style import new_deck
    prs = new_deck()
    build(prs)
    prs.save("out/Maruti_Sarvam_page2_use_cases.pptx")
