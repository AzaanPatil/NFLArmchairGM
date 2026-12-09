"""
export_trade_review: the spreadsheet outside reviewers fill in while the
trade grades are in private beta.

One row per team per graded trade, the "check first" trades on top and
then the biggest trades first (trades that are too small or can't be
graded yet are listed on their own tab), with our grades for both views,
the facts behind "Did they get their guy?", and yellow columns for the
reviewer's own calls. A Summary tab counts their answers with formulas.

Needs openpyxl (the `dev` extras). Writes to exports/ (git-ignored):
    python manage.py export_trade_review
    python manage.py export_trade_review --out C:/somewhere/review.xlsx
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from trades.models import FamousTrade, GradedTradeSide, GradedTrade, MediaGrade, OutcomeReview
from trades.serializers import SOURCES

FONT = "Arial"
GRADES = ["A+", "A", "A-", "B+", "B", "B-", "C", "D", "F"]
FAIR = ["Agree", "Too harsh", "Too generous", "Not sure"]
GUY = ["Yes", "No", "Mixed", "Not sure"]
UNGRADED = ("Not graded yet", "Too small to grade")

COLUMNS = [  # (header, width, key)
    ("Trade #", 9, "trade_id"),
    ("Date", 11, "date"),
    ("Team", 7, "team"),
    ("Traded with", 11, "with"),
    ("What they got", 44, "got"),
    ("What they gave", 44, "gave"),
    ("Got, at the time (pts)", 12, "received_then"),
    ("Gave, at the time (pts)", 12, "given_then"),
    ("Net, at the time (pts)", 12, None),          # formula
    ("Grade at the time", 10, "grade_then"),
    ("Got, with hindsight (pts)", 12, "received_now"),
    ("Gave, with hindsight (pts)", 12, "given_now"),
    ("Net, with hindsight (pts)", 12, None),       # formula
    ("Grade with hindsight", 11, "grade_now"),
    ("Who won, at the time", 14, "verdict_then"),
    ("Who won, with hindsight", 14, "verdict_now"),
    ("What happened (facts)", 50, "outcome"),
    ("Our guess: got their guy?", 12, "guess"),
    ("Already reviewed", 22, "reviewed"),
    ("Check first", 9, "check"),
    ("Your view: is the hindsight grade fair?", 16, "in"),
    ("Your grade for this team", 11, "in"),
    ("Did they get their guy?", 11, "in"),
    ("Your notes", 40, "in"),
]
FIRST_INPUT = next(i for i, c in enumerate(COLUMNS, 1) if c[2] == "in")


class Command(BaseCommand):
    help = "Write the trade-grades review spreadsheet for outside reviewers"

    def add_arguments(self, parser):
        parser.add_argument("--out", default=None, help="Output .xlsx path (default: exports/)")

    def handle(self, *args, out=None, **options):
        try:
            from openpyxl import Workbook
        except ImportError:
            self.stderr.write("openpyxl isn't installed: pip install -e \".[dev]\"")
            return
        today = dt.date.today()
        path = Path(out) if out else Path(settings.BASE_DIR) / "exports" / f"trade-grades-review-{today}.xlsx"
        path.parent.mkdir(parents=True, exist_ok=True)

        trades = list(GradedTrade.objects.prefetch_related("sides").order_by("-trade_date", "-trade_id"))
        reviews = {(r.trade_id, r.team): r for r in OutcomeReview.objects.filter(verified=True)}
        graded = sorted((t for t in trades if t.verdict_then not in UNGRADED),
                        key=lambda t: (not _to_check(t, reviews), -sum(x.received_then for x in t.sides.all())))
        ungraded = [t for t in trades if t.verdict_then in UNGRADED]

        wb = Workbook()
        _read_me(wb.active, today, len(graded))
        rows = _review_sheet(wb.create_sheet("Trades to review"), graded, reviews)
        _summary(wb.create_sheet("Summary"), rows)
        _media_sheet(wb.create_sheet("Media grades"))
        _ungraded_sheet(wb.create_sheet("Not graded"), ungraded)
        wb.calculation.fullCalcOnLoad = True   # openpyxl stores no results: have Excel work them out on open
        wb.save(path)
        self.stdout.write(self.style.SUCCESS(f"Wrote {path} ({rows} team rows from {len(graded)} graded trades)."))


def _to_check(trade, reviews) -> bool:
    """A side where our guess and the hindsight grade disagree, and nobody has reviewed it yet."""
    return any(x.needs_review and (trade.trade_id, x.team) not in reviews for x in trade.sides.all())


# --- styling helpers -----------------------------------------------------------------

def _styles():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    return {
        "font": Font(name=FONT, size=10),
        "bold": Font(name=FONT, size=10, bold=True),
        "title": Font(name=FONT, size=14, bold=True),
        "head": Font(name=FONT, size=10, bold=True, color="FFFFFF"),
        "head_fill": PatternFill("solid", fgColor="1F3864"),
        "input_head_fill": PatternFill("solid", fgColor="7F6000"),
        "input_fill": PatternFill("solid", fgColor="FFFF00"),
        "band_fill": PatternFill("solid", fgColor="F2F2F2"),
        "flag_fill": PatternFill("solid", fgColor="FCE4D6"),
        "wrap": Alignment(wrap_text=True, vertical="top"),
        "top": Alignment(vertical="top"),
        "border": Border(bottom=Side(style="thin", color="BFBFBF")),
    }


def _write(ws, row, col, value, font=None, fill=None, align=None, fmt=None):
    s = _styles()
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = font or s["font"]
    if fill:
        cell.fill = fill
    cell.alignment = align or s["top"]
    if fmt:
        cell.number_format = fmt
    return cell


# --- sheets --------------------------------------------------------------------------

def _read_me(ws, today, n_trades):
    s = _styles()
    ws.title = "Read me"
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 100
    _write(ws, 1, 1, "Who Won the Trade? Review sheet (private beta)", s["title"], align=s["top"])
    lines = [
        ("Made", f"{today}. Private: please don't share outside the review group."),
        ("What this is", f"Our model's grades for {n_trades} NFL trades since 2002, one row per team. "
                         "We'd like your honest view on whether the grades and the \"got their guy\" "
                         "calls are right."),
        ("Two grades", "\"At the time\" is what each side was worth on the day of the trade. "
                       "\"With hindsight\" uses what actually happened: picks are revalued by where the "
                       "player would go in a redraft, and players by what they did for their new team."),
        ("Points", "Values are in Jimmy Johnson draft-chart points (the #1 pick = 3,000). "
                   "Net = what they got minus what they gave."),
        ("Grade bands", "Net of 1,200+ pts = A+ (and F for the other side), 700+ = A / D, 350+ = A- / C, "
                        "150+ = B+ / B-, anything closer = B (about even)."),
        ("Got their guy?", "\"What happened\" lists the facts: who became a starter for them (9+ games "
                           "started in a season) and for how long. \"Our guess\" is the algorithm's yes/no "
                           "from those facts. It can't judge nuance (a QB can start for years and still be a "
                           "bust), so on the site this verdict is only shown after a person reviews it. "
                           "\"Already reviewed\" shows the calls made so far."),
        ("Check first", "\"Yes\" where our guess and the hindsight grade disagree (for example \"got their "
                        "guy\" but an F). These are the rows we most want a second opinion on. "
                        "They're at the top; after them, the biggest trades come first. Use the filter "
                        "arrows in the header row to sort or filter however you like."),
        ("What to fill in", "Only the yellow columns on \"Trades to review\". Skip any row you don't have a "
                            "view on: blank is fine. The Summary tab counts your answers."),
        ("Your view", "Agree / Too harsh / Too generous / Not sure, about the hindsight grade."),
        ("Your grade", "Your own letter grade for that team's side of the trade (A+ to F)."),
        ("Got their guy?", "Yes / No / Mixed / Not sure. Mixed is fine for \"they got a starter, but not "
                           "the one they traded for\"."),
        ("Media grades", "Grades ESPN, SI, NFL.com, CBS and others gave at the time, next to our \"at the time\" "
                         "grade. Rows marked \"Needs a check\" were found but not yet confirmed on the page: "
                         "if you can, open the link and type the grade you see in the yellow column."),
        ("Not graded", "Trades we can't value yet (mostly players before 2015 or offensive linemen) or that "
                       "are too small to matter. They're listed on their own tab for reference."),
    ]
    row = 3
    for label, text in lines:
        _write(ws, row, 1, label, s["bold"])
        _write(ws, row, 2, text, align=s["wrap"])
        row += 1

    row += 1
    _write(ws, row, 1, "Example of a filled-in row", s["bold"])
    row += 1
    example = [("Trade", "2023 CAR-CHI (#1 pick for D.J. Moore and picks), CAR row"),
               ("Your view", "Agree"), ("Your grade", "F"), ("Got their guy?", "Yes"),
               ("Your notes", "Fleeced on value, but they did get their starting QB.")]
    for label, text in example:
        _write(ws, row, 1, label)
        _write(ws, row, 2, text, fill=s["input_fill"] if label != "Trade" else None)
        row += 1

    row += 1
    _write(ws, row, 1, "Data sources", s["bold"])
    for src in SOURCES:
        row += 1
        _write(ws, row, 1, src["name"])
        _write(ws, row, 2, src["url"])


def _review_sheet(ws, trades, reviews) -> int:
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    s = _styles()
    for col, (header, width, key) in enumerate(COLUMNS, 1):
        _write(ws, 1, col, header, s["head"],
               fill=s["input_head_fill"] if key == "in" else s["head_fill"], align=s["wrap"])
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.row_dimensions[1].height = 42
    ws.freeze_panes = ws.cell(row=2, column=5)

    letter = {key or header: get_column_letter(i) for i, (header, _, key) in enumerate(COLUMNS, 1)}
    row = 1
    for band, trade in enumerate(trades):
        sides = sorted(trade.sides.all(), key=lambda x: -x.net_then)
        teams = [x.team for x in sides]
        for side in sides:
            row += 1
            review = reviews.get((trade.trade_id, side.team))
            values = {
                "trade_id": trade.trade_id,
                "date": trade.trade_date,
                "team": side.team,
                "with": ", ".join(t for t in teams if t != side.team),
                "got": side.got, "gave": side.gave,
                "received_then": round(side.received_then), "given_then": round(side.given_then),
                "grade_then": side.grade_then,
                "received_now": round(side.received_now) if trade.hindsight_ready else None,
                "given_now": round(side.given_now) if trade.hindsight_ready else None,
                "grade_now": side.grade_now if trade.hindsight_ready else "Too soon",
                "verdict_then": trade.verdict_then,
                "verdict_now": trade.verdict_now if trade.hindsight_ready else "Too soon",
                "outcome": side.outcome,
                "guess": {True: "Yes", False: "No"}.get(side.suggested_got_their_guy, "Can't tell"),
                "reviewed": (f"{review.get_verdict_display()}: {review.note}" if review else ""),
                "check": "Yes" if side.needs_review and review is None else "",
            }
            fill = s["band_fill"] if band % 2 else None
            for col, (header, _, key) in enumerate(COLUMNS, 1):
                if key == "in":
                    _write(ws, row, col, None, fill=s["input_fill"], align=s["wrap"])
                    continue
                if key is None:   # net = got - gave
                    got_col = letter["received_then"] if "at the time" in header else letter["received_now"]
                    gave_col = letter["given_then"] if "at the time" in header else letter["given_now"]
                    value = f'=IF({got_col}{row}="","",{got_col}{row}-{gave_col}{row})'
                    _write(ws, row, col, value, fill=fill, fmt="#,##0;(#,##0);0")
                    continue
                fmt = ("yyyy-mm-dd" if key == "date" else
                       "#,##0;(#,##0);0" if key.startswith(("received", "given")) else None)
                cell_fill = s["flag_fill"] if key == "check" and values["check"] else fill
                wrap = s["wrap"] if key in ("got", "gave", "outcome", "reviewed") else None
                _write(ws, row, col, values[key], fill=cell_fill, align=wrap, fmt=fmt)

    last = max(row, 2)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{last}"
    for options, offset in ((FAIR, 0), (GRADES, 1), (GUY, 2)):
        dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True,
                            showErrorMessage=True, errorTitle="Pick from the list",
                            error="Please choose one of the options in the list.")
        col = get_column_letter(FIRST_INPUT + offset)
        dv.add(f"{col}2:{col}{last}")
        ws.add_data_validation(dv)
    return row - 1


def _summary(ws, rows: int):
    from openpyxl.utils import get_column_letter
    s = _styles()
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 12
    ws.column_dimensions["C"].width = 12
    last = rows + 1
    sheet = "'Trades to review'"
    fair = get_column_letter(FIRST_INPUT)
    guy = get_column_letter(FIRST_INPUT + 2)
    check = get_column_letter(next(i for i, c in enumerate(COLUMNS, 1) if c[2] == "check"))

    _write(ws, 1, 1, "Review progress (updates as you fill in the sheet)", s["title"])
    _write(ws, 3, 1, "Team rows to review", s["bold"])
    _write(ws, 3, 2, f"=COUNTA({sheet}!A2:A{last})", fmt="#,##0")
    _write(ws, 4, 1, "Rows you've reviewed (hindsight grade answered)", s["bold"])
    _write(ws, 4, 2, f"=COUNTA({sheet}!{fair}2:{fair}{last})", fmt="#,##0")
    _write(ws, 5, 1, "\"Check first\" rows", s["bold"])
    _write(ws, 5, 2, f'=COUNTIF({sheet}!{check}2:{check}{last},"Yes")', fmt="#,##0")
    _write(ws, 6, 1, "\"Check first\" rows you've reviewed", s["bold"])
    _write(ws, 6, 2, f'=COUNTIFS({sheet}!{check}2:{check}{last},"Yes",{sheet}!{fair}2:{fair}{last},"<>")',
           fmt="#,##0")

    _write(ws, 8, 1, "Is the hindsight grade fair?", s["bold"])
    _write(ws, 8, 2, "Answers", s["bold"])
    _write(ws, 8, 3, "Share", s["bold"])
    for i, option in enumerate(FAIR):
        r = 9 + i
        _write(ws, r, 1, option)
        _write(ws, r, 2, f'=COUNTIF({sheet}!{fair}2:{fair}{last},"{option}")', fmt="#,##0")
        _write(ws, r, 3, f"=IF($B$4=0,0,B{r}/$B$4)", fmt="0.0%")

    start = 9 + len(FAIR) + 1
    _write(ws, start, 1, "Did they get their guy?", s["bold"])
    _write(ws, start, 2, "Answers", s["bold"])
    for i, option in enumerate(GUY):
        r = start + 1 + i
        _write(ws, r, 1, option)
        _write(ws, r, 2, f'=COUNTIF({sheet}!{guy}2:{guy}{last},"{option}")', fmt="#,##0")


def _ungraded_sheet(ws, trades):
    from openpyxl.utils import get_column_letter
    s = _styles()
    headers = [("Trade #", 9), ("Date", 11), ("Teams", 11), ("Why it isn't graded", 30), ("Details", 70)]
    for col, (h, w) in enumerate(headers, 1):
        _write(ws, 1, col, h, s["head"], fill=s["head_fill"], align=s["wrap"])
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.freeze_panes = "A2"
    for row, t in enumerate(trades, 2):
        _write(ws, row, 1, t.trade_id)
        _write(ws, row, 2, t.trade_date, fmt="yyyy-mm-dd")
        _write(ws, row, 3, t.teams)
        _write(ws, row, 4, t.verdict_then)
        detail = t.not_graded_reason or ("Under 100 points changed hands" if t.minor else "")
        _write(ws, row, 5, detail, align=s["wrap"])
    ws.auto_filter.ref = f"A1:E{max(len(trades) + 1, 2)}"


def _media_sheet(ws):
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    s = _styles()
    headers = [("Trade #", 9, None), ("Trade", 34, None), ("Team", 7, None), ("Outlet", 18, None),
               ("Writer", 22, None), ("Date", 11, None), ("Their grade", 9, None), ("Our grade at the time", 10, None),
               ("Status", 14, None), ("Link", 50, None),
               ("Grade on the page (if you checked)", 14, "in"), ("Your notes", 34, "in")]
    for col, (h, w, key) in enumerate(headers, 1):
        _write(ws, 1, col, h, s["head"], fill=s["input_head_fill"] if key == "in" else s["head_fill"],
               align=s["wrap"])
        ws.column_dimensions[get_column_letter(col)].width = w
    ws.row_dimensions[1].height = 42
    ws.freeze_panes = "C2"

    titles = {f.trade_id: f.title for f in FamousTrade.objects.all()}
    ours = {(x.trade.trade_id, x.team): x.grade_then for x in GradedTradeSide.objects.select_related("trade")}
    grades = sorted(MediaGrade.objects.all(),
                    key=lambda m: (m.verified, -(FamousTrade.objects.filter(trade_id=m.trade_id).count()),
                                   m.trade_id, m.team, m.outlet))
    row = 1
    for m in grades:
        row += 1
        values = [m.trade_id, titles.get(m.trade_id, ""), m.team, m.outlet, m.writer, m.published,
                  m.grade_printed or m.grade, ours.get((m.trade_id, m.team)) or "Not graded",
                  "Verified" if m.verified else "Needs a check", m.url]
        for col, v in enumerate(values, 1):
            fill = s["flag_fill"] if col == 9 and not m.verified else None
            _write(ws, row, col, v, fill=fill, fmt="yyyy-mm-dd" if col == 6 else None)
        link = ws.cell(row=row, column=10)
        link.hyperlink = m.url
        for col in (11, 12):
            _write(ws, row, col, None, fill=s["input_fill"] if not m.verified else None)
    last = max(row, 2)
    ws.auto_filter.ref = f"A1:L{last}"
    dv = DataValidation(type="list", formula1='"A+,A,A-,B+,B,B-,C+,C,C-,D+,D,D-,F,No grade on page"',
                        allow_blank=True)
    dv.add(f"K2:K{last}")
    ws.add_data_validation(dv)

