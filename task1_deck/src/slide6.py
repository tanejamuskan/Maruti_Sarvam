"""Closing content page: how Sarvam's stack runs Wave 1 and extends to later waves (v8 dark theme)."""
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from deck_style import rect, shape_text, textbox, write
from slide4 import BG, CARD, CYAN, GREEN, HILITE, LEFT, MUTED, RIGHT, SLATE, WHITE, section, wave_dot

MARK = "out/img/sarvam_mark_white.png"

LAYERS = [
    ("Samvaad", "Runs calls and campaigns", "2251FF"),
    ("Saaras v4", "Hears 22 Indian languages", "1E60F6"),
    ("Sarvam-105B", "Acts in Maruti's systems", "1A70EC"),
    ("Prism", "Makes yes or no calls", "1580E2"),
    ("Bulbul v4 Flash", "Speaks 11 languages", "1090D8"),
]

USE_CASES = ["Instant lead call-back", "Test drive booking", "Phone service booking"]

CELLS = [
    ["Calls every web lead within 5 minutes",
     "Answers every showroom call, 24/7",
     "Takes booking calls; runs reminder campaigns"],
    ["Hears model names such as Fronx as keyterms",
     "Follows the caller's language as it switches",
     "Captures registration numbers and faults"],
    ["Qualifies the buyer and updates the CRM",
     "Checks dealer slots and books the drive",
     "Books a workshop slot, confirms on WhatsApp"],
    ["Scores each lead hot, warm or cold",
     "Flags buyers to pass to a consultant now",
     "Flags complaints and safety faults"],
    ["Sales voice; says NEXA and Arena correctly",
     "One consistent Maruti voice in all languages",
     "Customer care voice for reminder calls"],
]

EXTENSIONS = [
    ("Dubbing", "**Regional launches (Wave 2):** dubs launch films into Indian languages, "
                "as Ather Energy does with Sarvam"),
    ("Document AI", "**Vehicle finance calls (Wave 2):** reads KYC and income papers in "
                    "23 languages to speed up loans"),
    ("Call analytics", "**Sales call insights (Wave 2):** transcribes showroom calls by "
                         "speaker and scores why test drives do not convert"),
    ("Sarvam-105B", "**Owner helpline (Wave 2):** answers from Maruti's manuals and policies, "
                    "with every answer grounded in a source"),
    ("Model training", "**A Maruti-owned model (Wave 3):** tuned on Maruti's own calls, with "
                         "the trained weights delivered to Maruti"),
]

STEPS = [
    ("Connect", "Weeks 0 to 4",
     "Link Samvaad to the CRM, dealer calendars and workshop system; load Maruti model names"),
    ("Pilot", "Weeks 4 to 12",
     "Run the three agents at pilot outlets in three languages against matched control outlets"),
    ("Scale", "Month 6",
     "Board reviews results against the ROI case and extends the platform to all outlets and Wave 2"),
]


def hexrgb(h):
    return RGBColor.from_string(h)


def stack_matrix(s):
    x0, x1 = LEFT, 8.55
    section(s, x0, x1 - x0, "How Sarvam's stack runs each Wave 1 agent")
    lw = 2.1
    gap = 0.06
    cw = (x1 - x0 - lw - 3 * gap) / 3
    cols = [x0 + lw + gap + i * (cw + gap) for i in range(3)]

    hy = 1.93
    s.shapes.add_picture(MARK, Inches(x0 + 0.02), Inches(hy + 0.01), Inches(0.27), Inches(0.27))
    _, tf = textbox(s, x0 + 0.36, hy + 0.02, lw - 0.4, 0.26)
    write(tf, ["Sarvam stack"], size=11, color=WHITE, bold_all=True, after=0)
    for x, name in zip(cols, USE_CASES):
        wave_dot(s, x + 0.04, hy + 0.03, d=0.22)
        _, tf = textbox(s, x + 0.3, hy + 0.02, cw - 0.3, 0.26)
        write(tf, [name], size=10.5, color=WHITE, bold_all=True, after=0)

    y = 2.25
    rh, rg = 0.48, 0.04
    for (prod, role, col), cells in zip(LAYERS, CELLS):
        chip = rect(s, x0, y, lw, rh, hexrgb(col))
        shape_text(chip, [f"**{prod}**", role], size=10, color=WHITE, margin=0.08, after=0,
                   align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)
        for x, text in zip(cols, cells):
            cell = rect(s, x, y, cw, rh, CARD)
            shape_text(cell, [text], size=10, color=WHITE, margin=0.07, after=0,
                       align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)
        y += rh + rg

    chip = rect(s, x0, y, lw, rh, HILITE, line=GREEN)
    shape_text(chip, ["**Sarvam Inference**", "Hosts the whole stack in India"], size=10,
               color=WHITE, margin=0.08, after=0, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE)
    band = rect(s, cols[0], y, x1 - cols[0], rh, HILITE, line=GREEN)
    shape_text(band, ["**Data stays in India:** Sarvam's India-hosted cloud, or air-gapped on "
                      "Maruti's own servers, as UIDAI (Aadhaar) runs it today"],
               size=10, color=WHITE, margin=0.1, after=0, align=PP_ALIGN.LEFT,
               anchor=MSO_ANCHOR.MIDDLE)


def extensions(s):
    x0 = 8.85
    w = RIGHT - x0
    section(s, x0, w, "The same stack extends to later waves")
    y = 1.95
    chip_w = 1.12
    for prod, text in EXTENSIONS:
        chip = rect(s, x0, y + 0.04, chip_w, 0.3, None, line=CYAN, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        shape_text(chip, [prod], size=10, color=CYAN, bold_all=True, margin=0.02,
                   align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        _, tf = textbox(s, x0 + chip_w + 0.1, y, w - chip_w - 0.1, 0.58)
        write(tf, [text], size=10, color=WHITE, after=0)
        y += 0.66


def next_steps(s):
    y, h = 5.5, 0.92
    _, tf = textbox(s, LEFT, y - 0.02, 1.3, h, anchor=MSO_ANCHOR.MIDDLE)
    write(tf, ["**Next steps**", "From pilot to scale"], size=11, color=WHITE, after=2)
    x = LEFT + 1.45
    bw = (RIGHT - x - 2 * 0.1) / 3
    for i, (name, when, text) in enumerate(STEPS):
        bx = x + i * (bw + 0.1)
        rect(s, bx, y, bw, h, CARD, line=GREEN if i == 0 else SLATE)
        num = rect(s, bx + 0.12, y + 0.12, 0.3, 0.3, GREEN, shape=MSO_SHAPE.OVAL)
        shape_text(num, [str(i + 1)], size=11, color=BG, bold_all=True, margin=0,
                   align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        _, tf = textbox(s, bx + 0.5, y + 0.1, bw - 0.6, 0.3)
        write(tf, [f"**{name}:** {when}"], size=12, color=WHITE, after=0)
        _, tf = textbox(s, bx + 0.12, y + 0.42, bw - 0.24, 0.5)
        write(tf, [text], size=10, color=MUTED, after=0)


def build_slide(prs):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = BG
    title = s.shapes.title
    title.left, title.top, title.width, title.height = (Inches(0.61), Inches(0.38),
                                                        Inches(12.12), Inches(0.95))
    tf = title.text_frame
    tf.text = ("Sarvam's stack runs all three Wave 1 agents on one India-hosted platform, and "
               "the same stack extends to the later waves")
    for p in tf.paragraphs:
        for r in p.runs:
            r.font.name = "Georgia"
            r.font.size = Pt(26)
            r.font.bold = True
            r.font.color.rgb = WHITE

    stack_matrix(s)
    extensions(s)
    next_steps(s)

    banner = rect(s, LEFT, 6.58, RIGHT - LEFT, 0.38, None, line=WHITE)
    shape_text(banner, ["A working prototype on this stack already books test drives and services "
                        "by voice in Indian languages (tata-sarvam.vercel.app)"],
               size=13, color=WHITE, bold_all=True, margin=0.05, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
    _, tf = textbox(s, LEFT, 7.07, RIGHT - LEFT, 0.2)
    write(tf, ["Source: Sarvam developer documentation and official GitHub (sarvamai, Dec 2026); "
               "Sarvam Epoch 2026 announcements (Jul 2026); Sarvam customer stories (UIDAI, Ather "
               "Energy); Riya prototype (Task 2); use case design and next steps are team proposals"],
          size=8, color=WHITE, after=0)

    s.notes_slide.notes_text_frame.text = "\n".join([
        "Talk track",
        "Every Wave 1 agent is the same five Sarvam components in a different configuration, so "
        "Maruti buys one platform, not three tools. Samvaad runs the calls, Saaras hears, "
        "Sarvam-105B reasons and acts in Maruti's systems, Prism makes the yes or no calls, and "
        "Bulbul speaks. All of it can run in India or on Maruti's own servers. The same stack "
        "then carries Wave 2 and 3, and a prototype already works today.",
        "",
        "Verified from Sarvam's official documentation and GitHub (Dec 2026)",
        "Saaras v4: 22 Indian languages plus English, auto language detection, code-mix mode, "
        "keyterm prompting for up to 50 terms (used here for car model names).",
        "Sarvam-105B: open-weight mixture-of-experts model (Apache 2.0, ~10B active parameters), "
        "trained in India; the 'conversations' variant (32K context) is tuned for voice agents. "
        "sarvam-30b and sarvam-m are deprecated.",
        "Prism: Decisions API returning a calibrated probability for yes or no, choice and score "
        "questions; INR 4 per 1M input tokens, no output cost.",
        "Bulbul v4 Flash: 200+ persona voices (including customer care and sales styles), 11 "
        "languages, pronunciation dictionaries for brand names.",
        "Document AI (Sarvam Vision, 3B): parse, extract, classify and split documents in 23 "
        "languages. Dubbing API: video and audio localisation with voice cloning.",
        "",
        "Indicative or secondary",
        "Samvaad features (phone numbers, outbound campaigns, known-caller lists, tools, "
        "analytics, WhatsApp templates): from developer SDKs built on Sarvam's documented API.",
        "Sarvam Inference (India-hosted), managed training with weights delivered to the "
        "customer, Samvaad at INR 3.5 a minute and 325M+ voice minutes served: announced at "
        "Epoch, Jul 2026, as reported by attendees.",
        "UIDAI air-gapped deployment and Ather Energy dubbing: Sarvam customer stories, as on "
        "pages 2 and 3.",
        "Cell-level designs (for example hot, warm or cold scoring, WhatsApp confirmation) and the "
        "next steps are team proposals to confirm with Sarvam's solutions team.",
        "Prototype: Riya runs on Saaras, Sarvam-105B and Bulbul v3 with sample data; it is not "
        "an official Maruti service.",
    ])
    return s


def main(src, out_full, out_single):
    prs = Presentation(src)
    s = build_slide(prs)
    ids = prs.slides._sldIdLst
    sld = list(ids)[-1]
    ids.remove(sld)
    ids.insert(len(ids) - 1, sld)
    prs.save(out_full)

    single = Presentation(out_full)
    ids = single.slides._sldIdLst
    keep = list(ids)[-2]
    for sid in list(ids):
        if sid is not keep:
            single.part.drop_rel(sid.rId)
            ids.remove(sid)
    single.save(out_single)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
