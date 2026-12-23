"""Builds the Wave 1 ROI backup workbook (live Excel formulas, three scenarios)."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "061E79"
INPUT_FILL = PatternFill("solid", fgColor="FFF6D5")
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
SUB_FILL = PatternFill("solid", fgColor="E8EEFF")
TOTAL_FILL = PatternFill("solid", fgColor="D9E1F2")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
BLUE_FONT = Font(name="Arial", size=10, color="0000FF")
BLACK = Font(name="Arial", size=10)
BOLD = Font(name="Arial", size=10, bold=True)
WHITE_BOLD = Font(name="Arial", size=10, bold=True, color="FFFFFF")
TITLE = Font(name="Georgia", size=14, bold=True, color=NAVY)
NOTE = Font(name="Arial", size=9, italic=True, color="595959")

SCEN = ["Conservative", "Base", "Optimistic"]
SC_COLS = ["E", "F", "G"]

CR = "#,##0.0"
PCT = "0%"
PCT1 = "0.0%"
INT = "#,##0"

# id, section, driver, unit, cons, base, opt, type, source or rationale, number format
ASSUMPTIONS = [
    ("GENERAL", None),
    ("ramp1", "General", "Benefit realised in year 1 (pilot, then scale)", "% of run rate",
     0.40, 0.50, 0.60, "Assumption",
     "Pilot in 2 to 3 regions for ~3 months, national rollout by month 6 to 9", PCT),
    ("ramp2", "General", "Benefit realised in year 2", "% of run rate", 0.80, 0.90, 1.00,
     "Assumption", "Full network adoption takes most of year 2", PCT),
    ("ramp3", "General", "Benefit realised in year 3", "% of run rate", 1.00, 1.00, 1.00,
     "Assumption", "Run rate", PCT),
    ("capex_mult", "General", "Build cost multiplier (risk of overrun)", "x", 1.30, 1.00, 0.85,
     "Assumption", "Conservative case adds 30% to every one-time build estimate", "0.00"),
    ("disc", "General", "Discount rate for NPV", "% a year", 0.12, 0.12, 0.12, "Assumption",
     "Indicative cost of capital for an Indian auto OEM", PCT),
    ("ai_rate", "General", "Sarvam voice agent price", "\u20b9 per minute", 3.50, 3.50, 3.00,
     "Published price",
     "Sarvam Voice Agents: \u20b93.50 pay as you go; \u20b93.00 on Business tier "
     "(\u20b91,99,999 a month commitment). Public price sheet read 30 Nov 2026", "0.00"),
    ("tel_rate", "General", "Telephony", "\u20b9 per minute", 0.40, 0.40, 0.40, "Published price",
     "Sarvam number at \u20b90.20 per 30 seconds (same price sheet)", "0.00"),
    ("human_rate", "General", "Fully loaded human agent cost", "\u20b9 per talk minute", 10, 12,
     15, "Published benchmark",
     "\u20b910 to 18 per talk minute (\u20b925 to 35K a month at 90 to 120 talk minutes a day); "
     "Haryana minimum wage up ~35% (page 2)", "0.0"),

    ("UC1: INSTANT LEAD CALL-BACK", None),
    ("l_leads", "UC1", "Sales leads a year (web, app, dealer, call centre)", "leads",
     3_000_000, 3_000_000, 3_000_000, "Assumption",
     "Maruti does not publish lead volumes; ~1.3 leads per car sold (~2.3M FY26). "
     "Validate with Maruti CRM", INT),
    ("l_slow", "UC1", "Leads not called back within 1 hour today", "% of leads", 0.25, 0.30,
     0.35, "Assumption",
     "HBR (2011): only 37% of firms respond within an hour. Validate with CRM timestamps", PCT),
    ("l_uplift", "UC1", "Conversion uplift on those leads", "percentage points", 0.005, 0.010,
     0.0125, "Assumption",
     "Deliberately below benchmarks: Tata Motors 4x digital lead conversion (pilot); "
     "dealer group +96% test drives per lead; leads called in 5 minutes 21x likelier to "
     "qualify (MIT and InsideSales)", PCT1),
    ("contrib_car", "UC1", "Contribution to Maruti per extra car", "\u20b9 per car", 40_000,
     50_000, 55_000, "Assumption",
     "~7% of an average realisation of ~\u20b97 lakh; excludes dealer margin. Validate with "
     "Maruti finance", INT),
    ("l_min", "UC1", "AI minutes per lead", "minutes", 6, 6, 5, "Assumption",
     "Two connected calls of ~3 minutes (call-back plus reminder)", "0.0"),
    ("l_cap_int", "UC1", "Build: CRM and lead system integration", "\u20b9 Cr, one time", 1.2,
     1.2, 1.2, "Assumption", "~6 engineers for ~6 months plus system integrator fees", CR),
    ("l_cap_design", "UC1", "Build: conversation design, 10+ languages, testing", "\u20b9 Cr, one time",
     0.8, 0.8, 0.8, "Assumption", "Scripts, knowledge base, automated test calls by language", CR),
    ("l_cap_pilot", "UC1", "Build: pilot and dealer change management", "\u20b9 Cr, one time",
     0.7, 0.7, 0.7, "Assumption", "2 to 3 pilot regions, dealer sales staff training", CR),
    ("l_run", "UC1", "Run team: operations, quality checks, escalation desk", "\u20b9 Cr a year",
     1.5, 1.2, 1.0, "Assumption", "~8 to 10 people plus monitoring tools", CR),

    ("UC2: TEST DRIVE BOOKING", None),
    ("t_calls", "UC2", "Inbound sales calls a year (dealers and call centre)", "calls",
     3_000_000, 3_000_000, 3_000_000, "Assumption",
     "~1.3 inbound sales calls per car sold. Validate with call centre and dealer telephony data",
     INT),
    ("t_missed", "UC2", "Calls unanswered or after hours today", "% of calls", 0.10, 0.15, 0.18,
     "Assumption", "AI answers every call 24/7; human staff cover showroom hours only", PCT),
    ("t_book", "UC2", "Recovered callers who book a test drive", "% of recovered calls", 0.10,
     0.12, 0.13, "Assumption", "Inbound sales callers have high intent", PCT),
    ("t_conv", "UC2", "Test drive to purchase conversion", "% of test drives", 0.20, 0.22, 0.23,
     "Assumption", "Validate with Maruti sales funnel data", PCT),
    ("t_incr", "UC2", "Share of those sales that are incremental", "% of sales", 0.30, 0.35, 0.45,
     "Assumption", "The rest would have bought a Maruti anyway via another channel", PCT),
    ("t_deflect", "UC2", "Calls handled end to end by AI, freeing human agents", "% of calls",
     0.30, 0.40, 0.50, "Assumption", "Prices, variants, availability and bookings", PCT),
    ("t_min", "UC2", "Minutes per call", "minutes", 4, 4, 4, "Assumption", "", "0.0"),
    ("t_cap_int", "UC2", "Build: dealer test drive calendar integration", "\u20b9 Cr, one time",
     0.8, 0.8, 0.8, "Assumption", "Reuses the UC1 voice platform", CR),
    ("t_cap_route", "UC2", "Build: inbound call routing and number set-up", "\u20b9 Cr, one time",
     0.5, 0.5, 0.5, "Assumption", "", CR),
    ("t_run", "UC2", "Run team", "\u20b9 Cr a year", 0.8, 0.6, 0.5, "Assumption",
     "Shares the UC1 operations team", CR),

    ("UC3: PHONE SERVICE BOOKING AND REMINDERS", None),
    ("s_visits", "UC3", "Vehicles serviced a year", "visits", 28_000_000, 28_000_000, 28_000_000,
     "Maruti data", "FY26, Maruti filings (page 2)", INT),
    ("s_phone", "UC3", "Service visits booked by phone", "% of visits", 0.30, 0.40, 0.40,
     "Assumption", "Rest are walk-ins, app or dealer-initiated. Validate with dealer data", PCT),
    ("s_ai", "UC3", "Booking calls handled end to end by AI", "% of booking calls", 0.15, 0.25,
     0.40, "Assumption", "Storyline assumption of 25%", PCT),
    ("s_min", "UC3", "Minutes per booking call", "minutes", 4, 4, 4, "Assumption", "", "0.0"),
    ("s_due", "UC3", "Owners due for paid service who do not book today", "owners a year",
     5_000_000, 5_000_000, 5_000_000, "Assumption",
     "~18% of the serviced base; target list for AI reminder calls", INT),
    ("s_recover", "UC3", "Extra visits won back by AI reminder calls", "% of target owners",
     0.02, 0.03, 0.04, "Assumption",
     "Benchmark: Martin Group 9,000 extra bookings and $2M+ service revenue in 90 days", PCT),
    ("s_margin", "UC3", "Contribution to Maruti per extra service visit", "\u20b9 per visit", 750,
     1_000, 1_250, "Assumption", "Genuine parts and lubricants margin; excludes dealer labour",
     INT),
    ("s_rem_min", "UC3", "Minutes per reminder call", "minutes", 1.5, 1.5, 1.5, "Assumption", "",
     "0.0"),
    ("s_cap_int", "UC3", "Build: workshop slot integration (4,369 workshops)", "\u20b9 Cr, one time",
     2.0, 2.0, 2.0, "Assumption", "Dealer management system links; largest integration in Wave 1",
     CR),
    ("s_cap_rem", "UC3", "Build: reminder engine and consent capture", "\u20b9 Cr, one time", 0.6,
     0.6, 0.6, "Assumption", "Call timing rules, opt-out, DPDP consent records", CR),
    ("s_cap_pilot", "UC3", "Build: pilot and workshop training", "\u20b9 Cr, one time", 0.6, 0.6,
     0.6, "Assumption", "", CR),
    ("s_run", "UC3", "Run team", "\u20b9 Cr a year", 1.5, 1.2, 1.0, "Assumption", "", CR),

    ("SHARED WAVE 1 COSTS", None),
    ("p_cap", "Shared", "Platform set-up: India-hosted or on-premise deployment, security review",
     "\u20b9 Cr, one time", 1.5, 1.5, 1.5, "Assumption", "", CR),
    ("p_pmo", "Shared", "Programme office and change management", "\u20b9 Cr a year", 1.5, 1.5,
     1.5, "Assumption", "", CR),
    ("p_comp", "Shared", "Data protection, call recording storage and audit", "\u20b9 Cr a year",
     0.5, 0.5, 0.5, "Assumption", "DPDP Act compliance", CR),
]

BENCHMARKS = [
    ("Forrester Total Economic Impact study of IBM Watson Assistant (composite customer)",
     "3 year ROI", "337%", "Payback under 6 months",
     "IBM materials citing Forrester TEI", "Published; vendor commissioned", "roi"),
    ("Self-published dataset of 165 AI deployments in production (2026)",
     "Annual gain / investment", "1.6x median", "60% of 200 deployments pay back within 12 months",
     "denisatlan/ai-roi-dataset (DOI 10.5281/zenodo.17795133)",
     "Published; not peer reviewed, author was a provider", "floor"),
    ("Tata Motors, AI lead engagement pilot", "Digital lead conversion", "4x",
     "Cost per qualified lead down 55%", "Page 3 of this deck (sources as cited there)",
     "Published case result", "uplift"),
    ("Dealer group, AI lead response", "Test drives per lead", "+96%",
     "41 second response time", "Page 3 of this deck", "Published case result", "uplift"),
    ("Cars24, sales call insights", "Sales conversion", "+35%", "",
     "Page 3 of this deck", "Published case result", "uplift"),
    ("Martin Management Group, AI service booking", "Service revenue in 90 days", "$2M+",
     "~9,000 extra service bookings", "Page 3 of this deck", "Published case result", "uplift"),
    ("MIT and InsideSales Lead Response Management study (2007)",
     "Odds of qualifying a lead called in 5 vs 30 minutes", "21x", "15,000+ leads, 6 companies",
     "Oldroyd and Elkington, 2007", "Published research", "uplift"),
    ("Harvard Business Review, 'The Short Life of Online Sales Leads' (2011)",
     "Odds of qualifying a lead called within 1 hour vs later", "7x",
     "Only 37% of firms responded within an hour", "Oldroyd, McElheran and Elkington, 2011",
     "Published research", "uplift"),
    ("Indian AI voice agent and telecaller prices",
     "Cost per minute, AI vs human", "\u20b93 to 3.50 vs \u20b910 to 18", "AI ~70 to 80% cheaper",
     "Public price sheet of 17 Indian providers (30 Nov 2026); VoxTurn via Tribune India",
     "Published prices", "cost"),
]


class Book:
    def __init__(self):
        self.wb = Workbook()
        self.ref = {}

    def sheet(self, name, first=False):
        ws = self.wb.active if first else self.wb.create_sheet(name)
        ws.title = name
        ws.sheet_view.showGridLines = False
        return ws


def header_row(ws, row, labels, widths=None):
    for i, lab in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=lab)
        c.font = WHITE_BOLD
        c.fill = HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.border = BOX
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w


def build_assumptions(bk):
    ws = bk.sheet("Assumptions")
    ws["A1"] = "Assumptions (blue cells are inputs; change them and every sheet updates)"
    ws["A1"].font = TITLE
    ws["A2"] = ("All values in \u20b9 Cr unless stated (1 Cr = 10 million). Scenario columns: "
                "conservative uses cautious benefits and higher costs.")
    ws["A2"].font = NOTE
    header_row(ws, 4, ["ID", "Use case", "Driver", "Unit"] + SCEN + ["Type", "Source or rationale"],
               [12, 9, 58, 20, 14, 14, 14, 18, 90])
    r = 5
    for item in ASSUMPTIONS:
        if item[1] is None:
            c = ws.cell(row=r, column=1, value=item[0])
            c.font = BOLD
            for col in range(1, 10):
                ws.cell(row=r, column=col).fill = SUB_FILL
            r += 1
            continue
        aid, uc, driver, unit, lo, mid, hi, typ, src, fmt = item
        vals = [aid, uc, driver, unit, lo, mid, hi, typ, src]
        for col, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=col, value=v)
            c.font = BLACK
            c.border = BOX
            c.alignment = Alignment(wrap_text=col in (3, 9), vertical="top")
        for col in (5, 6, 7):
            c = ws.cell(row=r, column=col)
            c.font = BLUE_FONT
            c.fill = INPUT_FILL
            c.number_format = fmt
        bk.ref[aid] = r
        r += 1
    ws.freeze_panes = "E5"
    return ws


def a(bk, aid, col):
    return f"Assumptions!{col}{bk.ref[aid]}"


class UCSheet:
    """Writes rows of three-scenario formulas; {x} placeholders resolve per scenario."""

    def __init__(self, bk, name, title, subtitle):
        self.bk = bk
        self.ws = bk.sheet(name)
        self.rows = {}
        self.r = 5
        ws = self.ws
        ws["A1"] = title
        ws["A1"].font = TITLE
        ws["A2"] = subtitle
        ws["A2"].font = NOTE
        header_row(ws, 4, ["Line", "", "Logic", "Unit"] + SCEN, [52, 2, 62, 16, 15, 15, 15])
        ws.freeze_panes = "E5"

    def section(self, text):
        c = self.ws.cell(row=self.r, column=1, value=text)
        c.font = BOLD
        for col in range(1, 8):
            self.ws.cell(row=self.r, column=col).fill = SUB_FILL
        self.r += 1

    def line(self, key, label, logic, unit, expr, fmt=CR, bold=False, total=False):
        ws = self.ws
        ws.cell(row=self.r, column=1, value=label).font = BOLD if bold else BLACK
        ws.cell(row=self.r, column=3, value=logic).font = NOTE
        ws.cell(row=self.r, column=4, value=unit).font = BLACK
        for col in SC_COLS:
            formula = "=" + self.resolve(expr, col)
            c = ws[f"{col}{self.r}"]
            c.value = formula
            c.number_format = fmt
            c.font = BOLD if bold else BLACK
            c.border = BOX
            if total:
                c.fill = TOTAL_FILL
        if total:
            ws.cell(row=self.r, column=1).fill = TOTAL_FILL
        self.rows[key] = self.r
        self.r += 1
        return self.r - 1

    def resolve(self, expr, col):
        out = expr.replace("{col}", col)
        for aid in sorted(self.bk.ref, key=len, reverse=True):
            out = out.replace("{" + aid + "}", a(self.bk, aid, col))
        for key in sorted(self.rows, key=len, reverse=True):
            out = out.replace("[" + key + "]", f"{col}{self.rows[key]}")
        return out

    def gap(self):
        self.r += 1

    def three_year(self, benefit_key, var_opex_key, fixed_opex_key, capex_key):
        self.section("3 year view (benefits and usage costs ramp up; run team and build costs do not)")
        for y in (1, 2, 3):
            self.line(f"b{y}", f"Benefit, year {y}", f"Run rate benefit x year {y} ramp", "\u20b9 Cr",
                      f"[{benefit_key}]*{{ramp{y}}}")
        for y in (1, 2, 3):
            self.line(f"o{y}", f"Operating cost, year {y}",
                      f"Usage cost x ramp + run team", "\u20b9 Cr",
                      f"[{var_opex_key}]*{{ramp{y}}}+[{fixed_opex_key}]")
        self.line("capex3", "Build cost (capex), year 1", "One time", "\u20b9 Cr", f"[{capex_key}]")
        self.line("tb", "Total benefit, 3 years", "", "\u20b9 Cr", "[b1]+[b2]+[b3]", bold=True)
        self.line("tc", "Total investment, 3 years", "Capex + 3 years of opex", "\u20b9 Cr",
                  "[capex3]+[o1]+[o2]+[o3]", bold=True)
        self.line("tcopex", "of which opex", "", "\u20b9 Cr", "[o1]+[o2]+[o3]")
        self.line("net", "Net benefit, 3 years", "", "\u20b9 Cr", "[tb]-[tc]", bold=True)
        self.line("roi", "ROI, 3 years", "(Total benefit - total investment) / total investment",
                  "%", "[net]/[tc]", fmt=PCT, bold=True, total=True)
        self.line("npv", "NPV at discount rate", "Year 1 net includes build cost", "\u20b9 Cr",
                  "NPV({disc},[b1]-[o1]-[capex3],[b2]-[o2],[b3]-[o3])", bold=True)
        self.line("payback", "Payback", "Months until cumulative net cash flow turns positive",
                  "months",
                  "IF([b1]-[o1]>=[capex3],[capex3]/(([b1]-[o1])/12),"
                  "IF([b1]-[o1]+[b2]-[o2]>=[capex3],12+([capex3]-([b1]-[o1]))/(([b2]-[o2])/12),"
                  "IF([b1]-[o1]+[b2]-[o2]+[b3]-[o3]>=[capex3],"
                  "24+([capex3]-([b1]-[o1])-([b2]-[o2]))/(([b3]-[o3])/12),99)))",
                  fmt="0", bold=True, total=True)
        self.line("benefit_ratio", "Run rate benefit / run rate cost", "", "x",
                  f"[{benefit_key}]/([{var_opex_key}]+[{fixed_opex_key}])", fmt="0.0x")


def build_uc1(bk):
    s = UCSheet(bk, "UC1 Lead call-back", "UC1: Instant lead call-back (sales)",
                "A multilingual voice agent calls every new lead within 5 minutes, qualifies "
                "interest and books a test drive or dealer visit")
    s.section("Revenue: extra cars sold from leads that today wait too long")
    s.line("slow", "Leads not called back within 1 hour", "Leads x share slow today", "leads",
           "{l_leads}*{l_slow}", fmt=INT)
    s.line("cars", "Extra cars sold", "Slow leads x conversion uplift", "cars",
           "[slow]*{l_uplift}", fmt=INT)
    s.line("rev", "Extra contribution to Maruti", "Extra cars x contribution per car / 1 Cr",
           "\u20b9 Cr a year", "[cars]*{contrib_car}/10^7")
    s.line("benefit", "Run rate benefit", "", "\u20b9 Cr a year", "[rev]", bold=True, total=True)
    s.gap()
    s.section("Investment: build (capex)")
    s.line("c1", "CRM and lead system integration", "Estimate x build multiplier", "\u20b9 Cr",
           "{l_cap_int}*{capex_mult}")
    s.line("c2", "Conversation design, 10+ languages, testing", "", "\u20b9 Cr",
           "{l_cap_design}*{capex_mult}")
    s.line("c3", "Pilot and dealer change management", "", "\u20b9 Cr", "{l_cap_pilot}*{capex_mult}")
    s.line("capex", "Total capex", "", "\u20b9 Cr", "[c1]+[c2]+[c3]", bold=True, total=True)
    s.gap()
    s.section("Investment: running cost (opex, run rate)")
    s.line("minutes", "AI call minutes", "All leads x minutes per lead", "minutes a year",
           "{l_leads}*{l_min}", fmt=INT)
    s.line("usage", "Sarvam voice agent and telephony", "Minutes x (Sarvam + telephony rate)",
           "\u20b9 Cr a year", "[minutes]*({ai_rate}+{tel_rate})/10^7")
    s.line("run", "Run team", "", "\u20b9 Cr a year", "{l_run}")
    s.line("opex", "Total opex, run rate", "", "\u20b9 Cr a year", "[usage]+[run]", bold=True,
           total=True)
    s.gap()
    s.three_year("benefit", "usage", "run", "capex")
    s.line("breakeven", "Break-even conversion uplift", "Uplift at which 3 year benefit equals "
           "3 year investment", "percentage points",
           "[tc]/([slow]*{contrib_car}/10^7*({ramp1}+{ramp2}+{ramp3}))", fmt="0.00%", bold=True)
    s.line("be_ratio", "One extra sale needed per", "Slow leads per extra car at break-even",
           "slow leads", "1/[breakeven]", fmt=INT)
    return s


def build_uc2(bk):
    s = UCSheet(bk, "UC2 Test drive booking", "UC2: Test drive booking (inbound, 24/7)",
                "A voice agent answers every inbound sales call in the caller's language, answers "
                "questions and books a test drive at the nearest showroom or at home")
    s.section("Revenue: extra cars from calls that today go unanswered")
    s.line("recovered", "Calls answered that are missed today", "Inbound calls x share missed",
           "calls", "{t_calls}*{t_missed}", fmt=INT)
    s.line("tds", "Extra test drives booked", "Recovered calls x booking rate", "test drives",
           "[recovered]*{t_book}", fmt=INT)
    s.line("cars", "Extra cars sold (incremental)", "Test drives x conversion x incremental share",
           "cars", "[tds]*{t_conv}*{t_incr}", fmt=INT)
    s.line("rev", "Extra contribution to Maruti", "Extra cars x contribution per car / 1 Cr",
           "\u20b9 Cr a year", "[cars]*{contrib_car}/10^7")
    s.section("Cost saving: human agent time freed")
    s.line("deflected", "Calls handled end to end by AI", "Inbound calls x AI share", "calls",
           "{t_calls}*{t_deflect}", fmt=INT)
    s.line("saving", "Human agent cost avoided", "Calls x minutes x human cost per minute",
           "\u20b9 Cr a year", "[deflected]*{t_min}*{human_rate}/10^7")
    s.line("benefit", "Run rate benefit", "Revenue + saving", "\u20b9 Cr a year", "[rev]+[saving]",
           bold=True, total=True)
    s.gap()
    s.section("Investment: build (capex)")
    s.line("c1", "Dealer test drive calendar integration", "Estimate x build multiplier", "\u20b9 Cr",
           "{t_cap_int}*{capex_mult}")
    s.line("c2", "Inbound call routing and number set-up", "", "\u20b9 Cr",
           "{t_cap_route}*{capex_mult}")
    s.line("capex", "Total capex", "", "\u20b9 Cr", "[c1]+[c2]", bold=True, total=True)
    s.gap()
    s.section("Investment: running cost (opex, run rate)")
    s.line("minutes", "AI call minutes", "Deflected plus recovered calls x minutes",
           "minutes a year", "([deflected]+[recovered])*{t_min}", fmt=INT)
    s.line("usage", "Sarvam voice agent and telephony", "Minutes x (Sarvam + telephony rate)",
           "\u20b9 Cr a year", "[minutes]*({ai_rate}+{tel_rate})/10^7")
    s.line("run", "Run team", "", "\u20b9 Cr a year", "{t_run}")
    s.line("opex", "Total opex, run rate", "", "\u20b9 Cr a year", "[usage]+[run]", bold=True,
           total=True)
    s.gap()
    s.three_year("benefit", "usage", "run", "capex")
    s.line("breakeven", "Break-even extra cars a year", "Cars at which 3 year benefit equals "
           "3 year investment after the agent time saving; 0 means the saving alone pays back",
           "cars a year",
           "MAX(0,([tc]-[saving]*({ramp1}+{ramp2}+{ramp3}))/({contrib_car}/10^7*({ramp1}+{ramp2}+{ramp3})))",
           fmt=INT, bold=True)
    return s


def build_uc3(bk):
    s = UCSheet(bk, "UC3 Service booking", "UC3: Phone service booking and reminders (after-sales)",
                "A voice agent answers service booking calls, fills workshop capacity and calls "
                "owners who are due for service but have not booked")
    s.section("Cost saving: booking calls handled by AI")
    s.line("bcalls", "Service booking calls", "Vehicles serviced x share booked by phone", "calls",
           "{s_visits}*{s_phone}", fmt=INT)
    s.line("aicalls", "Handled end to end by AI", "Booking calls x AI share", "calls",
           "[bcalls]*{s_ai}", fmt=INT)
    s.line("saving", "Human agent cost avoided", "AI calls x minutes x human cost per minute",
           "\u20b9 Cr a year", "[aicalls]*{s_min}*{human_rate}/10^7")
    s.section("Revenue: service visits won back by reminder calls")
    s.line("extra", "Extra service visits", "Target owners x win-back rate", "visits",
           "{s_due}*{s_recover}", fmt=INT)
    s.line("rev", "Extra contribution to Maruti", "Visits x contribution per visit / 1 Cr",
           "\u20b9 Cr a year", "[extra]*{s_margin}/10^7")
    s.line("benefit", "Run rate benefit", "Saving + revenue", "\u20b9 Cr a year", "[saving]+[rev]",
           bold=True, total=True)
    s.gap()
    s.section("Investment: build (capex)")
    s.line("c1", "Workshop slot integration (4,369 workshops)", "Estimate x build multiplier",
           "\u20b9 Cr", "{s_cap_int}*{capex_mult}")
    s.line("c2", "Reminder engine and consent capture", "", "\u20b9 Cr", "{s_cap_rem}*{capex_mult}")
    s.line("c3", "Pilot and workshop training", "", "\u20b9 Cr", "{s_cap_pilot}*{capex_mult}")
    s.line("capex", "Total capex", "", "\u20b9 Cr", "[c1]+[c2]+[c3]", bold=True, total=True)
    s.gap()
    s.section("Investment: running cost (opex, run rate)")
    s.line("minutes", "AI call minutes", "Booking minutes + reminder minutes", "minutes a year",
           "[aicalls]*{s_min}+{s_due}*{s_rem_min}", fmt=INT)
    s.line("usage", "Sarvam voice agent and telephony", "Minutes x (Sarvam + telephony rate)",
           "\u20b9 Cr a year", "[minutes]*({ai_rate}+{tel_rate})/10^7")
    s.line("run", "Run team", "", "\u20b9 Cr a year", "{s_run}")
    s.line("opex", "Total opex, run rate", "", "\u20b9 Cr a year", "[usage]+[run]", bold=True,
           total=True)
    s.gap()
    s.three_year("benefit", "usage", "run", "capex")
    s.line("breakeven", "Break-even win-back rate", "Win-back rate at which 3 year benefit "
           "equals 3 year investment after the agent time saving; 0 means the saving alone pays back",
           "% of target owners",
           "MAX(0,([tc]-[saving]*({ramp1}+{ramp2}+{ramp3}))/({s_due}*{s_margin}/10^7*({ramp1}+{ramp2}+{ramp3})))",
           fmt="0.0%", bold=True)
    return s


def build_shared(bk):
    s = UCSheet(bk, "Shared costs", "Shared Wave 1 costs (platform, programme, compliance)",
                "Costs that no single use case owns; included in the Wave 1 total")
    s.line("zero", "Benefit", "Shared costs carry no direct benefit", "\u20b9 Cr a year", "0")
    s.line("capex", "Platform set-up (India-hosted or on-premise, security review)",
           "Estimate x build multiplier", "\u20b9 Cr", "{p_cap}*{capex_mult}")
    s.line("run", "Programme office, change management, compliance", "", "\u20b9 Cr a year",
           "{p_pmo}+{p_comp}")
    s.gap()
    s.three_year("zero", "zero", "run", "capex")
    return s


def build_total(bk, ucs, shared):
    s = UCSheet(bk, "Wave 1 total", "Wave 1 total: three use cases plus shared costs",
                "Sums the 3 year cash flows of every Wave 1 sheet")
    parts = ucs + [shared]

    def total(key):
        return "+".join(f"'{p.ws.title}'!{{col}}{p.rows[key]}" for p in parts)

    s.section("Run rate")
    s.line("benefit", "Run rate benefit", "Sum of use cases", "\u20b9 Cr a year",
           "+".join(f"'{p.ws.title}'!{{col}}{p.rows['benefit']}" for p in ucs))
    s.line("capex", "Total capex", "Sum of all sheets", "\u20b9 Cr", total("capex3"))
    s.gap()
    s.section("3 year view")
    for y in (1, 2, 3):
        s.line(f"b{y}", f"Benefit, year {y}", "Sum of use cases", "\u20b9 Cr", total(f"b{y}"))
    for y in (1, 2, 3):
        s.line(f"o{y}", f"Operating cost, year {y}", "Sum of all sheets", "\u20b9 Cr", total(f"o{y}"))
    s.line("capex3", "Build cost (capex), year 1", "", "\u20b9 Cr", "[capex]")
    s.line("tb", "Total benefit, 3 years", "", "\u20b9 Cr", "[b1]+[b2]+[b3]", bold=True)
    s.line("tc", "Total investment, 3 years", "Capex + 3 years of opex", "\u20b9 Cr",
           "[capex3]+[o1]+[o2]+[o3]", bold=True)
    s.line("tcopex", "of which opex", "", "\u20b9 Cr", "[o1]+[o2]+[o3]")
    s.line("net", "Net benefit, 3 years", "", "\u20b9 Cr", "[tb]-[tc]", bold=True)
    s.line("roi", "ROI, 3 years", "(Total benefit - total investment) / total investment", "%",
           "[net]/[tc]", fmt=PCT, bold=True, total=True)
    s.line("npv", "NPV at discount rate", "Year 1 net includes build cost", "\u20b9 Cr",
           "NPV({disc},[b1]-[o1]-[capex3],[b2]-[o2],[b3]-[o3])", bold=True)
    s.line("payback", "Payback", "Months from go-live until cumulative net cash flow turns positive",
           "months",
           "IF([b1]-[o1]>=[capex3],[capex3]/(([b1]-[o1])/12),"
           "IF([b1]-[o1]+[b2]-[o2]>=[capex3],12+([capex3]-([b1]-[o1]))/(([b2]-[o2])/12),99))",
           fmt="0", bold=True, total=True)
    s.line("y3net", "Net benefit in year 3 (run rate)", "", "\u20b9 Cr", "[b3]-[o3]", bold=True)
    return s


def build_summary(bk, ucs, shared, tot):
    ws = bk.wb.create_sheet("Summary", 0)
    ws.sheet_view.showGridLines = False
    ws["A1"] = "Wave 1 ROI summary: three voice use cases, 3 year view"
    ws["A1"].font = TITLE
    ws["A2"] = ("\u20b9 Cr. ROI = (3 year benefit - 3 year investment) / 3 year investment. "
                "Investment = build cost (capex) + 3 years of running cost (opex).")
    ws["A2"].font = NOTE
    cols = ["Use case", "Scenario", "Run rate benefit a year", "Capex (one time)",
            "Opex, 3 years", "Total investment, 3 years", "Total benefit, 3 years",
            "Net benefit, 3 years", "ROI, 3 years", "NPV", "Payback, months"]
    header_row(ws, 4, cols, [34, 14, 14, 13, 13, 15, 15, 15, 12, 12, 12])
    r = 5
    keys = ["benefit", "capex", "tcopex", "tc", "tb", "net", "roi", "npv", "payback"]
    fmts = [CR, CR, CR, CR, CR, CR, PCT, CR, "0"]
    names = ["UC1 Instant lead call-back", "UC2 Test drive booking", "UC3 Phone service booking",
             "Shared Wave 1 costs"]
    rows_by_scen = {sc: [] for sc in SC_COLS}
    for name, s in zip(names, ucs + [shared]):
        for sc_name, col in zip(SCEN, SC_COLS):
            ws.cell(row=r, column=1, value=name).font = BLACK
            ws.cell(row=r, column=2, value=sc_name).font = BOLD if sc_name == "Base" else BLACK
            for k, (key, fmt) in enumerate(zip(keys, fmts)):
                src_key = "zero" if (s is shared and key == "benefit") else key
                c = ws.cell(row=r, column=3 + k, value=f"='{s.ws.title}'!{col}{s.rows[src_key]}")
                c.number_format = fmt
                c.border = BOX
                c.font = BOLD if sc_name == "Base" else BLACK
                if s is shared and key in ("roi", "npv", "payback"):
                    c.value = None
            rows_by_scen[col].append(r)
            r += 1
        r += 1
    ws.cell(row=r, column=1, value="WAVE 1 TOTAL").font = BOLD
    r += 1
    total_rows = {}
    for sc_name, col in zip(SCEN, SC_COLS):
        ws.cell(row=r, column=1, value="Wave 1 total").font = BOLD
        ws.cell(row=r, column=2, value=sc_name).font = BOLD
        for k, (key, fmt) in enumerate(zip(keys, fmts)):
            c = ws.cell(row=r, column=3 + k, value=f"='{tot.ws.title}'!{col}{tot.rows[key]}")
            c.number_format = fmt
            c.font = BOLD
            c.fill = TOTAL_FILL
            c.border = BOX
        total_rows[col] = r
        r += 1
    ws.freeze_panes = "C5"
    return ws, total_rows


def build_benchmarks(bk, total_rows):
    ws = bk.sheet("Benchmarks")
    ws["A1"] = "Benchmarks: published case studies and research used to test the model"
    ws["A1"].font = TITLE
    ws["A2"] = ("Our base case is compared with published ROIs, and our uplift assumptions are kept "
                "well below published uplifts so that the conclusion does not rest on best cases.")
    ws["A2"].font = NOTE
    header_row(ws, 4, ["Benchmark", "Metric", "Published value", "Detail", "Source", "Evidence type"],
               [58, 40, 20, 40, 60, 34])
    r = 5
    for name, metric, val, detail, src, typ, _ in BENCHMARKS:
        for col, v in enumerate([name, metric, val, detail, src, typ], 1):
            c = ws.cell(row=r, column=col, value=v)
            c.font = BLACK
            c.border = BOX
            c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    ws.cell(row=r, column=1, value="How our model compares").font = BOLD
    r += 1
    header_row_r = r
    for i, lab in enumerate(["Check", "Our model (base)", "Benchmark", "Reading"], 1):
        c = ws.cell(row=r, column=i, value=lab)
        c.font = WHITE_BOLD
        c.fill = HEAD_FILL
    r += 1
    br = total_rows["F"]
    checks = [
        ("Wave 1 ROI over 3 years", f"=Summary!I{br}", "337% (Forrester, IBM Watson Assistant)",
         "Base case sits close to the published 3 year ROI"),
        ("Wave 1 ROI, conservative case", f"=Summary!I{total_rows['E']}",
         "60% of 200 AI deployments pay back within 12 months",
         "Conservative case still returns more than it costs, but pays back in ~18 months, slower "
         "than most deployments"),
        ("Wave 1 payback, base case (months from go-live)", f"=Summary!K{total_rows['F']}",
         "Under 6 months (Forrester, IBM Watson Assistant)", "In line"),
        ("Lead conversion uplift assumed", "=Assumptions!F" + str(bk.ref["l_uplift"]),
         "4x (Tata Motors), +96% test drives (dealer group), 21x odds (MIT)",
         "Base assumes ~10% relative lift on slow leads, far below published results"),
        ("Service visits won back", "=Assumptions!F" + str(bk.ref["s_recover"]),
         "~9,000 bookings in 90 days at one US dealer group (Martin Group)",
         "3% win-back on 5M owners is ~150,000 visits across ~4,400 workshops, ~34 per workshop "
         "a year"),
        ("AI cost per minute", "=Assumptions!F" + str(bk.ref["ai_rate"]) + "+Assumptions!F" +
         str(bk.ref["tel_rate"]), "\u20b910 to 18 for a human telecaller",
         "AI all-in cost is ~70% below a human agent"),
    ]
    for chk, ours, bench, reading in checks:
        vals = [chk, ours, bench, reading]
        for col, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=col, value=v)
            c.font = BLACK
            c.border = BOX
            c.alignment = Alignment(wrap_text=True, vertical="top")
        fmt = (PCT if "ROI" in chk else PCT1 if "uplift" in chk or "won back" in chk
               else "0" if "payback" in chk else "0.00")
        ws.cell(row=r, column=2).number_format = fmt
        r += 1
    return ws


def build_readme(bk):
    ws = bk.sheet("Read me", first=True)
    lines = [
        ("Maruti x Sarvam: Wave 1 ROI backup", TITLE),
        ("Backup to page 4 of the board document. Prepared December 2026.", NOTE),
        ("", BLACK),
        ("What the model covers", BOLD),
        ("The three Wave 1 voice use cases: instant lead call-back, test drive booking, phone "
         "service booking and reminders, plus shared platform, programme and compliance costs.",
         BLACK),
        ("", BLACK),
        ("How to read it", BOLD),
        ("Summary: results by use case and scenario, and the Wave 1 total.", BLACK),
        ("Assumptions: every input, with its type (Maruti data, published price or benchmark, "
         "assumption) and source. Blue cells on a cream fill are inputs.", BLACK),
        ("UC1, UC2, UC3, Shared costs: the full workout, from volumes to benefit, capex, opex, "
         "3 year cash flows, ROI, NPV and payback. Every cell is a live formula.", BLACK),
        ("Wave 1 total: the combined 3 year cash flows, ROI, NPV and payback.", BLACK),
        ("Benchmarks: published case studies and research, and how the model compares.", BLACK),
        ("", BLACK),
        ("Definitions", BOLD),
        ("Capex: one-time build cost (integration, conversation design, pilots, platform set-up).",
         BLACK),
        ("Opex: Sarvam usage (\u20b9 per minute) and telephony, which ramp with adoption, plus "
         "run teams, programme office and compliance, which do not.", BLACK),
        ("Benefit: extra contribution to Maruti (not dealer revenue) plus human agent cost "
         "avoided.", BLACK),
        ("ROI: (3 year benefit - 3 year investment) / 3 year investment. Payback: months until "
         "cumulative net cash flow turns positive.", BLACK),
        ("", BLACK),
        ("Caveats", BOLD),
        ("Lead volumes, call volumes and funnel rates are assumptions to validate with Maruti CRM, "
         "call centre and dealer data in the first 4 weeks of the pilot.", BLACK),
        ("Benefits exclude dealer margin and labour revenue, which would make the network case "
         "stronger.", BLACK),
    ]
    for i, (text, font) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=text)
        c.font = font
        c.alignment = Alignment(wrap_text=True)
    ws.column_dimensions["A"].width = 120


def build(path):
    bk = Book()
    build_readme(bk)
    build_assumptions(bk)
    ucs = [build_uc1(bk), build_uc2(bk), build_uc3(bk)]
    shared = build_shared(bk)
    tot = build_total(bk, ucs, shared)
    _, totals = build_summary(bk, ucs, shared, tot)
    build_benchmarks(bk, totals)
    order = ["Read me", "Summary", "Assumptions", "UC1 Lead call-back", "UC2 Test drive booking",
             "UC3 Service booking", "Shared costs", "Wave 1 total", "Benchmarks"]
    bk.wb._sheets = [bk.wb[n] for n in order]
    bk.wb.active = 1
    bk.wb.save(path)


if __name__ == "__main__":
    build("out/Maruti_Sarvam_Wave1_ROI_model.xlsx")
