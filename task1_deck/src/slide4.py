"""Page 4 (ROI) in the v8 dark theme, inserted into the user's deck before the closing page."""
import copy
import sys

from openpyxl import load_workbook
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from deck_style import hline, rect, shape_text, textbox, write

BG = RGBColor(0x05, 0x1C, 0x2C)
CARD = RGBColor(0x0B, 0x2A, 0x3F)
HILITE = RGBColor(0x0D, 0x3B, 0x3B)
GREEN = RGBColor(0x5B, 0xD4, 0x8B)
CYAN = RGBColor(0x00, 0xA9, 0xF4)
BLUE = RGBColor(0x22, 0x51, 0xFF)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0xB8, 0xC4, 0xCE)
SLATE = RGBColor(0x3D, 0x55, 0x66)

LEFT, RIGHT = 0.61, 12.73


def model_values(path="out/recalc/Maruti_Sarvam_Wave1_ROI_model.xlsx"):
    wb = load_workbook(path, data_only=True)

    def grab(sheet):
        ws = wb[sheet]
        out = {}
        for row in ws.iter_rows(min_row=5):
            label = row[0].value
            if label:
                out[label] = {"cons": row[4].value, "base": row[5].value, "opt": row[6].value}
        return out

    return {name: grab(name) for name in ["UC1 Lead call-back", "UC2 Test drive booking",
                                          "UC3 Service booking", "Shared costs", "Wave 1 total"]}


def cr(v, dp=0):
    return f"\u20b9{v:,.{dp}f} Cr"


def section(s, x, w, text):
    _, tf = textbox(s, x, 1.5, w, 0.28)
    write(tf, [text], size=14, color=WHITE, bold_all=True, after=0)
    hline(s, x, 1.83, w, color=CYAN, weight=1.25)


def wave_dot(s, x, y, d=0.24):
    dot = rect(s, x, y, d, d, GREEN, shape=MSO_SHAPE.OVAL)
    shape_text(dot, ["1"], size=10, color=BG, bold_all=True, margin=0)


def roi_table(s, m):
    x0, x_bar, x_roi, x_pay = LEFT, 3.75, 6.55, 7.55
    bar_w = 2.55
    section(s, x0, 8.25 - x0, "Return by use case: base case, 3 years from go-live")
    y = 1.92
    for x, w, lab, align in ((x0, 3.0, "Use case and how it creates value", PP_ALIGN.LEFT),
                             (x_bar, bar_w, "Investment vs benefit, \u20b9 Cr", PP_ALIGN.LEFT),
                             (x_roi - 0.1, 1.05, "ROI", PP_ALIGN.CENTER),
                             (x_pay, 0.75, "Payback", PP_ALIGN.CENTER)):
        _, tf = textbox(s, x, y, w, 0.22)
        write(tf, [lab], size=10, color=MUTED, bold_all=True, after=0, align=align)

    rows = [
        ("Instant lead call-back", "UC1 Lead call-back",
         "{cars:,.0f} extra cars a year: 0.9M slow leads x 1 pt uplift x \u20b950K"),
        ("Test drive booking", "UC2 Test drive booking",
         "{cars:,.0f} extra cars from missed calls, plus agent time freed"),
        ("Phone service booking", "UC3 Service booking",
         "{calls:.1f}M calls handled by AI and {visits:,.0f} visits won back"),
    ]
    scale = max(m[k]["Total benefit, 3 years"]["base"] for _, k, _ in rows) * 1.12
    y = 2.2
    row_h = 0.74
    for name, key, driver in rows:
        v = m[key]
        g = lambda label: v[label]["base"]
        if key.startswith("UC1"):
            drv = driver.format(cars=g("Extra cars sold"))
        elif key.startswith("UC2"):
            drv = driver.format(cars=g("Extra cars sold (incremental)"))
        else:
            drv = driver.format(calls=g("Handled end to end by AI") / 1e6,
                                visits=g("Extra service visits"))
        rect(s, x0, y, RIGHT - x0 - 4.48, row_h - 0.06, CARD)
        wave_dot(s, x0 + 0.08, y + 0.08)
        _, tf = textbox(s, x0 + 0.4, y + 0.06, 2.75, 0.24)
        write(tf, [name], size=12, color=WHITE, bold_all=True, after=0)
        _, tf = textbox(s, x0 + 0.1, y + 0.33, 3.0, 0.34)
        write(tf, [drv], size=10, color=MUTED, after=0)

        capex, opex = g("Build cost (capex), year 1"), g("of which opex")
        inv, ben = g("Total investment, 3 years"), g("Total benefit, 3 years")
        by = y + 0.1
        cw = bar_w * capex / scale
        ow = bar_w * opex / scale
        rect(s, x_bar, by, cw, 0.2, WHITE)
        rect(s, x_bar + cw, by, ow, 0.2, BLUE)
        _, tf = textbox(s, x_bar + cw + ow + 0.05, by - 0.02, 1.2, 0.24)
        write(tf, [f"{inv:,.0f}"], size=10, color=WHITE, bold_all=True, after=0)
        bw = bar_w * ben / scale
        rect(s, x_bar, by + 0.27, bw, 0.2, GREEN)
        _, tf = textbox(s, x_bar + bw + 0.05, by + 0.25, 0.7, 0.24)
        write(tf, [f"{ben:,.0f}"], size=10, color=GREEN, bold_all=True, after=0)

        roi = v["ROI, 3 years"]
        _, tf = textbox(s, x_roi - 0.1, y + 0.02, 1.05, 0.36, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [f"{roi['base']:.0%}"], size=18, color=GREEN, font="Georgia", bold_all=True,
              after=0, align=PP_ALIGN.CENTER)
        _, tf = textbox(s, x_roi - 0.2, y + 0.4, 1.25, 0.22)
        write(tf, [f"{roi['cons']:.0%} to {roi['opt']:.0%}"], size=10, color=MUTED, after=0,
              align=PP_ALIGN.CENTER)
        pay = g("Payback")
        _, tf = textbox(s, x_pay, y + 0.08, 0.75, 0.5, anchor=MSO_ANCHOR.MIDDLE)
        write(tf, [f"~{max(1, round(pay))} mo"], size=12, color=WHITE, bold_all=True, after=0,
              align=PP_ALIGN.CENTER)
        y += row_h

    sh = m["Shared costs"]
    rect(s, x0, y, RIGHT - x0 - 4.48, 0.36, None, line=SLATE)
    _, tf = textbox(s, x0 + 0.1, y + 0.06, 3.0, 0.24)
    write(tf, ["Shared platform, programme and compliance"], size=10, color=WHITE, after=0)
    capex, opex = sh["Build cost (capex), year 1"]["base"], sh["of which opex"]["base"]
    cw, ow = bar_w * capex / scale, bar_w * opex / scale
    rect(s, x_bar, y + 0.09, cw, 0.18, WHITE)
    rect(s, x_bar + cw, y + 0.09, ow, 0.18, BLUE)
    _, tf = textbox(s, x_bar + cw + ow + 0.05, y + 0.06, 1.2, 0.24)
    write(tf, [f"{capex + opex:,.0f}"], size=10, color=WHITE, bold_all=True, after=0)
    _, tf = textbox(s, x_roi - 0.2, y + 0.06, 2.1, 0.24)
    write(tf, ["Included in the total"], size=10, color=MUTED, after=0, align=PP_ALIGN.CENTER)

    ly = y + 0.44
    lx = x_bar
    for color, lab in ((WHITE, "Build (capex)"), (BLUE, "Running cost (opex)"),
                       (GREEN, "Benefit")):
        rect(s, lx, ly + 0.05, 0.14, 0.14, color)
        _, tf = textbox(s, lx + 0.19, ly, 1.4, 0.22)
        write(tf, [lab], size=10, color=MUTED, after=0)
        lx += 0.32 + 0.075 * len(lab)
    _, tf = textbox(s, x0 + 0.1, ly, 3.0, 0.22)
    write(tf, ["ROI range: conservative to optimistic case"], size=10, color=MUTED, after=0)


def benchmarks(s, m):
    x0 = 8.55
    w = RIGHT - x0
    section(s, x0, w, "Our inputs sit below published results")
    t = m["Wave 1 total"]["ROI, 3 years"]
    base, cons, opt = t["base"], t["cons"], t["opt"]
    forrester = 3.37

    _, tf = textbox(s, x0, 1.92, w, 0.22)
    write(tf, ["Wave 1 ROI over 3 years vs published"], size=10, color=MUTED, bold_all=True,
          after=0)
    ax_y, ax_x, ax_w, vmax = 2.62, x0 + 0.05, w - 0.2, 7.0

    def px(v):
        return ax_x + ax_w * v / vmax

    rect(s, ax_x, ax_y, ax_w, 0.06, SLATE)
    rect(s, px(cons), ax_y - 0.07, px(opt) - px(cons), 0.2, CARD, line=GREEN)
    _, tf = textbox(s, px(cons), ax_y + 0.16, 1.5, 0.2)
    write(tf, [f"{cons:.0%} conservative"], size=10, color=MUTED, after=0)
    _, tf = textbox(s, px(opt) - 1.5, ax_y + 0.16, 1.5, 0.2)
    write(tf, [f"{opt:.0%} optimistic"], size=10, color=MUTED, after=0, align=PP_ALIGN.RIGHT)
    d = 0.22
    rect(s, px(base) - d / 2, ax_y - 0.08, d, d, GREEN, shape=MSO_SHAPE.OVAL)
    _, tf = textbox(s, px(base) - 0.75, ax_y - 0.37, 1.0, 0.24)
    write(tf, [f"Ours {base:.0%}"], size=11, color=GREEN, bold_all=True, after=0,
          align=PP_ALIGN.RIGHT)
    rect(s, px(forrester) - 0.1, ax_y - 0.07, 0.2, 0.2, CYAN, shape=MSO_SHAPE.DIAMOND)
    _, tf = textbox(s, px(forrester) + 0.08, ax_y - 0.37, 1.7, 0.24)
    write(tf, ["Forrester 337%"], size=11, color=CYAN, bold_all=True, after=0)

    rows = [
        ("Lead conversion", "+1 pt on slow leads", "4x conversion (Tata Motors)"),
        ("Service win-back", "~34 visits per workshop a year",
         "~9,000 bookings in 90 days (Martin Group)"),
        ("Cost per minute", "\u20b93.90 AI vs \u20b912 human",
         "\u20b93 to 3.50 Sarvam; \u20b910 to 18 human"),
        ("Payback", f"~{round(m['Wave 1 total']['Payback']['base'])} months from go-live",
         "Under 6 months (Forrester)"),
    ]
    y = 3.1
    c1, c2 = x0 + 1.25, x0 + 2.55
    for x, wd, lab, col in ((x0, 1.2, "Driver", MUTED), (c1, 1.35, "Ours (base)", GREEN),
                            (c2, w - 2.55, "Published", CYAN)):
        _, tf = textbox(s, x, y, wd, 0.22)
        write(tf, [lab], size=10, color=col, bold_all=True, after=0)
    y += 0.27
    for driver, ours, pub in rows:
        hline(s, x0, y - 0.03, w, color=SLATE, weight=0.75)
        for x, wd, text, col, bold in ((x0, 1.22, driver, WHITE, True), (c1, 1.28, ours, WHITE, False),
                                       (c2, w - 2.55, pub, WHITE, False)):
            _, tf = textbox(s, x, y, wd, 0.46)
            write(tf, [text], size=10, color=col, bold_all=bold, after=0)
        y += 0.52


def totals(s, m):
    t = m["Wave 1 total"]
    g = lambda k: t[k]["base"]
    y, h = 5.42, 0.98
    rect(s, LEFT, y, RIGHT - LEFT, h, HILITE, line=GREEN)
    _, tf = textbox(s, LEFT + 0.15, y + 0.1, 1.5, 0.8, anchor=MSO_ANCHOR.MIDDLE)
    write(tf, ["**Wave 1 total**", "Base case, 3 years"], size=11, color=WHITE, after=2)
    kpis = [
        (cr(g("Total investment, 3 years")),
         f"invested: {cr(g('Build cost (capex), year 1'))} build, "
         f"{cr(g('of which opex'))} running"),
        (cr(g("Total benefit, 3 years")), "benefit: extra contribution and agent cost saved"),
        (f"{g('ROI, 3 years'):.0%}",
         f"ROI; {t['ROI, 3 years']['cons']:.0%} to {t['ROI, 3 years']['opt']:.0%} across cases"),
        (cr(g("NPV at discount rate")), "net present value at 12%"),
        (f"~{round(g('Payback'))} months", "payback from go-live"),
    ]
    x = LEFT + 1.75
    kw = (RIGHT - x - 0.1) / len(kpis)
    for i, (num, cap) in enumerate(kpis):
        _, tf = textbox(s, x + i * kw, y + 0.1, kw - 0.15, 0.42)
        write(tf, [num], size=22, color=GREEN if i == 2 else WHITE, font="Georgia",
              bold_all=True, after=0)
        _, tf = textbox(s, x + i * kw, y + 0.53, kw - 0.15, 0.42)
        write(tf, [cap], size=10, color=MUTED, after=0)


def build_slide(prs, m):
    layout = prs.slide_layouts[5]
    s = prs.slides.add_slide(layout)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = BG
    title = s.shapes.title
    title.left, title.top, title.width, title.height = (Inches(0.61), Inches(0.38),
                                                        Inches(12.12), Inches(0.95))
    t = m["Wave 1 total"]
    tf = title.text_frame
    tf.text = (f"Wave 1 returns ~{cr(t['Total benefit, 3 years']['base'])} on "
               f"~{cr(t['Total investment, 3 years']['base'])} over three years, a "
               f"~{round(t['ROI, 3 years']['base'] * 10) * 10:.0f}% ROI in line with published "
               "AI case studies")
    for p in tf.paragraphs:
        for r in p.runs:
            r.font.name = "Georgia"
            r.font.size = Pt(26)
            r.font.bold = True
            r.font.color.rgb = WHITE

    roi_table(s, m)
    benchmarks(s, m)
    totals(s, m)

    uc1 = m["UC1 Lead call-back"]
    banner = rect(s, LEFT, 6.58, RIGHT - LEFT, 0.38, None, line=WHITE)
    shape_text(banner, [f"Lead call-back breaks even at one extra sale per "
                        f"~{round(uc1['One extra sale needed per']['base'], -1):,.0f} slow leads; "
                        "the agent time saved alone pays for the two booking agents"],
               size=13, color=WHITE, bold_all=True, margin=0.05)
    _, tf = textbox(s, LEFT, 7.07, RIGHT - LEFT, 0.2)
    write(tf, ["Source: Excel backup (Maruti_Sarvam_Wave1_ROI_model.xlsx); Forrester Total Economic "
               "Impact of IBM Watson Assistant; Sarvam public pricing (Nov 2026); MIT and InsideSales "
               "(2007); HBR (2011); case studies on page 3; volumes and funnel rates are team "
               "assumptions to validate with Maruti data"], size=8, color=WHITE, after=0)

    s.notes_slide.notes_text_frame.text = "\n".join([
        "All figures come from the Excel backup, base case unless stated. ROI is the 3 year net "
        "benefit divided by the 3 year investment.",
        "Benefit counts only Maruti's own gain: contribution on extra cars (~INR 50K a car) and "
        "genuine parts (~INR 1,000 a service visit), plus human agent cost avoided. Dealer "
        "margin and labour revenue are excluded.",
        "Investment = build cost (integration with CRM, dealer and workshop systems, conversation "
        "design, pilots, platform set-up) plus 3 years of running cost (Sarvam usage at INR 3.50 "
        "a minute plus INR 0.40 telephony, run teams, programme office, compliance).",
        "Benefits ramp 50% in year 1, 90% in year 2, 100% in year 3; usage cost ramps with them.",
        "Indicative: lead volume (3M a year), inbound sales calls (3M), share booked by phone "
        "(40%) and funnel rates are assumptions to validate with Maruti CRM and dealer data in "
        "the first 4 weeks. Vehicles serviced (28M, FY26) is Maruti data.",
        "Benchmarks: Forrester TEI of IBM Watson Assistant (337% ROI, payback under 6 months, "
        "vendor commissioned). Uplift benchmarks as on page 3.",
    ])
    return s


def move_slide(prs, slide, index):
    ids = prs.slides._sldIdLst
    sld = list(ids)[-1]
    ids.remove(sld)
    ids.insert(index, sld)


def main(src, out_full, out_single):
    m = model_values()
    prs = Presentation(src)
    s = build_slide(prs, m)
    move_slide(prs, s, len(prs.slides._sldIdLst) - 2)
    prs.save(out_full)

    single = Presentation(out_full)
    ids = single.slides._sldIdLst
    keep = list(ids)[4]
    for sid in list(ids):
        if sid is not keep:
            single.part.drop_rel(sid.rId)
            ids.remove(sid)
    single.save(out_single)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
