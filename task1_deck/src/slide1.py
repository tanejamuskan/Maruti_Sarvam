from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN

from deck_style import (BLACK, BLUE, GREY_BOX, GREY_RULE, GREY_TXT, LEFT, NAVY, TINT, WHITE,
                        WIDTH, blank_slide, footer, hline, notes, rect, shape_text, textbox,
                        title, vline, write)
from visuals import add_harvey

TOP = 1.72
GAP = 0.4
COL_W = (WIDTH - 2 * GAP) / 3


def col_x(i):
    return LEFT + i * (COL_W + GAP)


def column_head(s, i, label, header):
    x = col_x(i)
    circ = rect(s, x, TOP, 0.34, 0.34, NAVY, shape=MSO_SHAPE.OVAL)
    shape_text(circ, [str(i + 1)], size=12, bold_all=True, margin=0)
    _, tf = textbox(s, x + 0.44, TOP + 0.05, COL_W - 0.5, 0.25)
    write(tf, [label], size=11, color=BLUE, bold_all=True, after=0)
    _, tf = textbox(s, x, TOP + 0.44, COL_W, 0.52, anchor=MSO_ANCHOR.BOTTOM)
    write(tf, [header], size=14, color=BLACK, bold_all=True, after=0, line=0.95)
    hline(s, x, TOP + 1.02, COL_W, color=BLACK, weight=1.0)


def split_bar(s, x, y, w, caption, left_pct, left_label, right_label):
    _, tf = textbox(s, x, y, w, 0.22)
    write(tf, [caption], size=10, color=GREY_TXT, after=0)
    bar_y, h = y + 0.26, 0.42
    lw = w * left_pct / 100
    a = rect(s, x, bar_y, lw, h, NAVY)
    b = rect(s, x + lw, bar_y, w - lw, h, BLUE)
    shape_text(a, [f"{left_pct}%"], size=11, bold_all=True, margin=0.02)
    shape_text(b, [f"{100 - left_pct}%"], size=14, bold_all=True, margin=0.02)
    _, tf = textbox(s, x, bar_y + h + 0.03, w / 2, 0.2)
    write(tf, [left_label], size=10, color=NAVY, bold_all=True, after=0)
    _, tf = textbox(s, x + w / 2, bar_y + h + 0.03, w / 2, 0.2)
    write(tf, [right_label], size=10, color=BLUE, bold_all=True, after=0, align=PP_ALIGN.RIGHT)


def big_stat(s, x, y, w, number, caption, num_w=1.25):
    _, tf = textbox(s, x, y, num_w, 0.6, anchor=MSO_ANCHOR.MIDDLE)
    write(tf, [number], size=28, color=BLUE, bold_all=True, after=0)
    _, tf = textbox(s, x + num_w + 0.08, y, w - num_w - 0.08, 0.6, anchor=MSO_ANCHOR.MIDDLE)
    write(tf, [caption], size=11, color=BLACK, after=0)


def takeaway(s, i, text):
    box = rect(s, col_x(i), 5.42, COL_W, 0.62, TINT)
    shape_text(box, [text], size=11, color=NAVY, align=PP_ALIGN.LEFT, margin=0.1)


SARVAM_ROWS = [
    ("Understands Indian languages and mixed speech", "22 languages, incl. Hinglish", 4, 2),
    ("Natural Indian voices", "11 languages", 4, 1),
    ("Data stays in India or on Maruti's servers", "Open models, India hosting", 4, 1),
    ("Cost per conversation at scale", "~\u20b93.5 per minute", 4, 2),
]


def build(prs, page=1):
    s = blank_slide(prs)
    title(s, "Maruti's next 10 million customers will talk, not type, and in their own "
             "language; Sarvam is built for exactly that", tag="PRELIMINARY; OUTSIDE IN")
    for i in (1, 2):
        vline(s, col_x(i) - GAP / 2, TOP, 4.32)

    column_head(s, 0, "WHY AI", "The customer mix is shifting towards Bharat")
    x = col_x(0)
    split_bar(s, x, TOP + 1.14, COL_W, "Maruti showrooms by location, % of 3,859",
              9, "8 largest metros", "Rest of India")
    split_bar(s, x, TOP + 2.08, COL_W, "Maruti outlets by main language of the state, % of 8,228",
              37, "Hindi", "Other Indian languages")
    big_stat(s, x, TOP + 3.0, COL_W, "~10%", "of Indians speak English, so text chat in English "
             "misses most buyers", num_w=1.05)
    takeaway(s, 0, "**Most new buyers are outside the metros and prefer their own language**")

    column_head(s, 1, "WHY NOW", "Dealer and service workloads are large and still growing")
    x = col_x(1)
    stats = [
        ("~2.2M", "cars sold in FY25, each after several calls, visits and test drives"),
        ("~30M", "Maruti cars sold in India to date, each due for regular service"),
        ("8,228", "showrooms and workshops across ~2,900 cities and towns"),
    ]
    for k, (num, cap) in enumerate(stats):
        y = TOP + 1.14 + k * 0.84
        big_stat(s, x, y, COL_W, num, cap)
        if k < 2:
            hline(s, x, y + 0.74, COL_W, color=GREY_RULE, weight=0.75)
    takeaway(s, 1, "**Call centre and dealer capacity only grows by adding people**")

    column_head(s, 2, "WHY SARVAM", "Sarvam fits Maruti's needs better than a global model")
    x = col_x(2)
    c1, c2 = x + COL_W - 1.3, x + COL_W - 0.55
    hy = TOP + 1.12
    for cx, lab, color in ((c1, "Sarvam", BLUE), (c2, "Global model", GREY_TXT)):
        _, tf = textbox(s, cx - 0.35, hy, 0.95, 0.22)
        write(tf, [lab], size=10, color=color, bold_all=True, align=PP_ALIGN.CENTER, after=0)
    hline(s, x, hy + 0.27, COL_W, color=GREY_RULE)
    row_h = 0.54
    for k, (crit, proof, sv, gl) in enumerate(SARVAM_ROWS):
        y = hy + 0.32 + k * row_h
        if k % 2 == 0:
            rect(s, x, y - 0.03, COL_W, row_h - 0.04, GREY_BOX)
        _, tf = textbox(s, x + 0.06, y, c1 - x - 0.45, row_h - 0.1, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [f"**{crit}**", proof], size=10, color=BLACK, after=1)
        add_harvey(s, sv, c1 + 0.01, y + (row_h - 0.1 - 0.26) / 2)
        add_harvey(s, gl, c2 + 0.01, y + (row_h - 0.1 - 0.26) / 2)
    takeaway(s, 2, "**Live prototype already books test drives and services in 9+ languages**")

    banner = rect(s, LEFT, 6.2, WIDTH, 0.42, NAVY)
    shape_text(banner, ["**Why now:** Indian language voice AI reached usable quality and cost in "
                        "2026, so Maruti can grow customers without growing headcount in step"],
               size=12, color=WHITE, align=PP_ALIGN.LEFT, margin=0.12)

    footer(s,
           "Source: Maruti Suzuki dealer locator (22 Dec 2026 extract); Maruti Suzuki annual report "
           "FY2024-25; Census of India 2011; Sarvam Epoch 2026 (Jul 2026); team analysis",
           note="Note: Metros are Delhi NCR, Mumbai, Bengaluru, Chennai, Kolkata, Hyderabad, Pune and "
                "Ahmedabad. Harvey balls are a team assessment for discussion. 10 million customers "
                "is ~5 years of domestic sales",
           page=page)

    notes(s, "\n".join([
        "Verified: outlet counts and geography are computed from Maruti Suzuki's own dealer "
        "locator (extract of 22 Dec 2026): 3,859 showrooms (3,150 Arena, 709 Nexa) and 4,369 "
        "workshops (8,228 outlets) in 2,872 cities and towns. ~8.6% of showrooms are in the eight "
        "largest metro areas. ~37% of all outlets are in Hindi belt states (UP, Bihar, MP, "
        "Rajasthan, Haryana, Delhi, Uttarakhand, HP, Jharkhand, Chhattisgarh, Chandigarh) and "
        "~63% elsewhere.",
        "To confirm against the FY2025-26 annual report: total sales (~2.2M is FY25, 2,234,266 "
        "units including exports), cumulative domestic sales (~30M milestone announced in 2024), "
        "and the company's own touchpoint counts, which include channels the locator does not "
        "list (e.g., mobile service).",
        "English speakers: ~10.6% of Indians reported English as a first, second or third "
        "language in Census 2011, the latest published language data.",
        "Sarvam figures as presented at Epoch 2026 (Jul 2026): speech recognition in 22 Indian "
        "languages plus English (Saaras), text to speech in 11 languages (Bulbul), Sarvam 30B and "
        "105B released as open weights under Apache 2.0 with India-hosted inference, Samvaad voice "
        "agents at ~INR 3.5 per minute. Indicative until confirmed in a commercial proposal.",
        "Global model ratings are a team judgement: global models handle major Indian languages "
        "in text but are weaker on code-mixed, accented phone audio, offer few native Indian "
        "voices, and process data outside India by default.",
        "Prototype: the Task 2 voice agent (Riya) built on Saaras, Sarvam-105B and Bulbul.",
    ]))
    return s


if __name__ == "__main__":
    from deck_style import new_deck
    prs = new_deck()
    build(prs)
    prs.save("out/Maruti_Sarvam_page1_why_AI.pptx")
