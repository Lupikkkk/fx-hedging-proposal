"""Builds the FX hedging proposal: numbers, charts, reports/summary.md and the client PDF.

Examples
--------
Default case (USD 2m receivable, collar cap 1.1100, 8% volatility, 50/50 forward and collar):
    python main.py

Another client case:
    python main.py --usd 5000000 --cap 1.12 --vol 0.07 --forward-share 0.75
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.fonts import addMapping
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import market_data as md
from analysis import run

REPORTS = Path(__file__).parent / "reports"

# Palette: "Quiet Analytics", shared with portfolio-risk-engine and treasury-alm-irrbb
NAVY, STEEL, STONE, WARM, CHARCOAL = "#101828", "#5B7C99", "#A3A3A3", "#FAFAF7", "#111111"
GREEN, COGNAC, MUTED = "#2F5D50", "#9C6B3C", "#555555"
SERIES = {  # strategy: (colour, line width, line style, chart label)
    "Unhedged": (STONE, 1.6, (0, (4, 3)), "Unhedged"),
    "Option": (COGNAC, 1.6, "-", "Option"),
    "Collar": (GREEN, 1.6, "-", "Collar"),
    "Forward": (STEEL, 1.6, "-", "Forward"),
    "Recommended": (NAVY, 2.6, "-", "Recommended mix"),
}


def eur(x: float) -> str:
    return f"EUR {x:,.0f}"


def k(x: float) -> str:
    return f"{x / 1000:,.0f}k"


# ---------------------------------------------------------------- charts
def setup_matplotlib() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["Inter", "Helvetica Neue", "Arial", "DejaVu Sans"],
        "figure.facecolor": WARM, "axes.facecolor": WARM, "savefig.facecolor": WARM,
        "axes.edgecolor": STONE, "axes.labelcolor": CHARCOAL, "text.color": CHARCOAL,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
        "axes.spines.right": False, "axes.titleweight": "regular", "axes.titlesize": 13,
        "axes.titlelocation": "left", "grid.color": STONE, "grid.alpha": 0.25, "grid.linewidth": 0.6,
    })


def chart_payoff(r: dict, path: Path) -> None:
    m, grid = r["mkt"], r["grid"]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ends = {}
    for name, (c, lw, ls, _) in SERIES.items():
        y = r["grid_results"][name] / 1e6
        ax.plot(grid, y, color=c, lw=lw, ls=ls, solid_capstyle="round")
        ends[name] = y[-1]
    placed = []
    for name in sorted(ends, key=ends.get):  # direct labels at the right end, nudged apart
        y = ends[name]
        for p in placed:
            if abs(y - p) < 0.02:
                y = p + 0.02
        placed.append(y)
        ax.text(grid[-1] + 0.003, y, SERIES[name][3], fontsize=9.5, va="center", color=CHARCOAL)
    for x, label, y, ha in [(m.spot, f"spot {m.spot:.4f}", 2.05, "right"), (m.forward, f"6M forward {m.forward:.4f}", 2.05, "left")]:
        ax.axvline(x, color=MUTED, lw=0.7, ls=":")
        ax.text(x + (0.002 if ha == "left" else -0.002), y, label, fontsize=8.5, color=MUTED, ha=ha)
    ax.set_xlim(grid[0], grid[-1] + 0.045)
    ax.set_ylim(1.60, 2.08)
    ax.set_xlabel("EUR/USD at maturity, June 2027 (USD per EUR)")
    ax.set_ylabel("EUR received, million")
    ax.set_title("EUR received on a USD 2m receivable, by hedge and EUR/USD at maturity", pad=12)
    ax.grid(axis="y")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def chart_range(r: dict, path: Path) -> None:
    order = ["Unhedged", "Option", "Collar", "Recommended", "Forward"]
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for i, name in enumerate(order):
        d, (c, lw, _, label) = r["dist"][name], SERIES[name]
        ax.plot([d["p5"] / 1e6, d["p95"] / 1e6], [i, i], color=c, lw=5 if name == "Recommended" else 4,
                solid_capstyle="round")
        ax.plot(d["median"] / 1e6, i, "o", ms=8, color=c, mec=WARM, mew=2)
        ax.text(d["p5"] / 1e6 - 0.006, i, k(d["p5"]), ha="right", va="center", fontsize=9, color=MUTED)
        ax.text(d["p95"] / 1e6 + 0.006, i, k(d["p95"]), ha="left", va="center", fontsize=9, color=MUTED)
    ax.set_yticks(range(len(order)), [SERIES[n][3] for n in order])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.set_xlim(1.60, 2.06)
    ax.set_xlabel("EUR received, million (bar: 5th to 95th percentile, dot: median)")
    ax.set_title("Range of outcomes over 200,000 simulated EUR/USD paths", pad=12)
    ax.grid(axis="x")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- tables
def strategy_rows(r: dict) -> list[tuple[str, str, str, str, str]]:
    m, d, scen, share = r["mkt"], r["dist"], r["scen"], r["forward_share"]
    mix = f"{share:.0%} forward + {1 - share:.0%} collar"
    return [
        ("Do nothing", "none", eur(d["Unhedged"]["p5"]) + "*", "unlimited", "Full exposure to a stronger euro"),
        (f"Forward at {m.forward:.4f}", "none", eur(r["forward_value"]), eur(r["forward_value"]),
         "All gain if the euro weakens"),
        (f"EUR call option, strike {r['cap']:.4f}", eur(r["premium_today"]), eur(scen["Option"][-1]), "unlimited",
         "The premium, paid upfront"),
        (f"Zero-cost collar {r['floor']:.4f}–{r['cap']:.4f}", "none", eur(scen["Collar"][-1]), eur(scen["Collar"][0]),
         f"Gain below {r['floor']:.4f}"),
        (f"Recommended: {mix}", "none", eur(scen["Recommended"][-1]), eur(scen["Recommended"][0]),
         "Part of the collar's upside"),
    ]


def write_csvs(r: dict) -> None:
    with open(REPORTS / "scenarios.csv", "w") as f:
        f.write("eurusd_at_maturity," + ",".join(n.lower() for n in SERIES) + "\n")
        for i, s in enumerate(r["grid"]):
            f.write(f"{s:.4f}," + ",".join(f"{r['grid_results'][n][i]:.2f}" for n in SERIES) + "\n")
    with open(REPORTS / "distribution.csv", "w") as f:
        f.write("strategy,p5,median,p95,min\n")
        for n in SERIES:
            d = r["dist"][n]
            f.write(f"{n.lower()},{d['p5']:.2f},{d['median']:.2f},{d['p95']:.2f},{d['min']:.2f}\n")


def write_summary(r: dict) -> None:
    m = r["mkt"]
    lines = [
        "# FX hedging proposal: summary", "",
        f"Market data as of {md.AS_OF}. Generated by `python main.py`.", "",
        "## Inputs", "",
        "| Input | Value |", "|---|---:|",
        f"| USD receivable | {r['usd']:,.0f} |",
        f"| EUR/USD spot | {m.spot:.4f} |",
        f"| 6M EUR rate (Euribor) | {m.r_eur:.3%} |",
        f"| 6M USD rate (Treasury bill) | {m.r_usd:.2%} |",
        f"| Implied volatility (assumption) | {m.vol:.0%} |",
        f"| Maturity | {m.t} years |", "",
        "## Prices", "",
        "| Item | Value |", "|---|---:|",
        f"| 6M forward (covered interest parity) | {m.forward:.4f} |",
        f"| EUR locked in by the forward | {r['forward_value']:,.0f} |",
        f"| EUR locked in by the money-market hedge | {r['mmh_value']:,.0f} |",
        f"| EUR call {r['cap']:.4f}, USD per EUR | {r['call_px']:.5f} |",
        f"| Option premium today, EUR | {r['premium_today']:,.0f} |",
        f"| Zero-cost collar floor | {r['floor']:.4f} |",
        f"| Loss per 1-cent rise in EUR/USD, EUR | {r['sens_per_cent']:,.0f} |", "",
        "## Strategies", "",
        "| Strategy | Cost today | Worst case | Best case |", "|---|---:|---:|---:|",
        *[f"| {a} | {b} | {c} | {d} |" for a, b, c, d, _ in strategy_rows(r)], "",
        "\\* 5th percentile; the unhedged position has no contractual floor.", "",
        "## Simulated range, EUR", "",
        "| Strategy | 5th pct | Median | 95th pct |", "|---|---:|---:|---:|",
        *[f"| {SERIES[n][3]} | {r['dist'][n]['p5']:,.0f} | {r['dist'][n]['median']:,.0f} | {r['dist'][n]['p95']:,.0f} |"
          for n in SERIES],
    ]
    (REPORTS / "summary.md").write_text("\n".join(lines) + "\n")


# ---------------------------------------------------------------- PDF
def register_fonts() -> tuple[str, str]:
    """Carlito if installed (as in the committed PDF), otherwise the built-in Helvetica."""
    d = Path("/usr/share/fonts/truetype/crosextra/")
    if (d / "Carlito-Regular.ttf").exists():
        for name, f in [("C", "Regular"), ("CB", "Bold"), ("CI", "Italic"), ("CBI", "BoldItalic")]:
            pdfmetrics.registerFont(TTFont(name, str(d / f"Carlito-{f}.ttf")))
        addMapping("C", 0, 0, "C"); addMapping("C", 1, 0, "CB"); addMapping("C", 0, 1, "CI"); addMapping("C", 1, 1, "CBI")
        return "C", "CB"
    return "Helvetica", "Helvetica-Bold"


def build_pdf(r: dict) -> Path:
    reg, bold = register_fonts()
    m = r["mkt"]
    navy, steel, tint = colors.HexColor(NAVY), colors.HexColor(STEEL), colors.HexColor("#EEF2F6")
    s_title = ParagraphStyle("t", fontName=bold, fontSize=19, leading=23, textColor=navy)
    s_sub = ParagraphStyle("s", fontName=reg, fontSize=10.5, leading=14, textColor=colors.HexColor(MUTED))
    s_h = ParagraphStyle("h", fontName=bold, fontSize=12.5, leading=16, textColor=navy, spaceBefore=10, spaceAfter=4)
    s_b = ParagraphStyle("b", fontName=reg, fontSize=10.5, leading=14.2, spaceAfter=4)
    s_bul = ParagraphStyle("bul", parent=s_b, leftIndent=12, bulletIndent=2, spaceAfter=2)
    s_small = ParagraphStyle("sm", fontName=reg, fontSize=9, leading=11.5, textColor=colors.HexColor(MUTED))
    s_cell = ParagraphStyle("c", fontName=reg, fontSize=9.5, leading=12)
    s_cellb = ParagraphStyle("cb", parent=s_cell, fontName=bold)
    s_box = ParagraphStyle("box", parent=s_b, fontSize=11, leading=15)
    W = A4[0] - 36 * mm
    story = []
    P = lambda t, s=s_b: story.append(Paragraph(t, s))
    bullets = lambda items: [story.append(Paragraph(i, s_bul, bulletText="•")) for i in items]
    table_style = [("LINEBELOW", (0, 0), (-1, 0), 0.8, navy), ("LINEBELOW", (0, 1), (-1, -2), 0.4, colors.HexColor("#dddddd")),
                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                   ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                   ("RIGHTPADDING", (0, 0), (-1, -1), 4)]

    unh, rec = r["dist"]["Unhedged"], r["dist"]["Recommended"]
    fwd_val, share = r["forward_value"], r["forward_share"]
    rec_worst, rec_best = r["scen"]["Recommended"][-1], r["scen"]["Recommended"][0]
    usd_txt = f"USD {r['usd']:,.0f}"

    P(f"Hedging a USD {r['usd'] / 1e6:g} million receivable", s_title)
    P(f"FX hedging proposal for {md.CLIENT} · market data as of {md.AS_OF} · prepared by Artem Lubkivskyi", s_sub)
    story.append(Spacer(1, 8))
    box = Table([[Paragraph(
        f"<b>Recommendation:</b> sell {share:.0%} of the {usd_txt} forward at <b>{m.forward:.4f}</b> and cover the rest "
        f"with a zero-cost collar between <b>{r['floor']:.4f}</b> and <b>{r['cap']:.4f}</b>. The company then receives "
        f"at least <b>{eur(rec_worst)}</b> in June 2027, keeps a share of any gain up to <b>{eur(rec_best)}</b>, "
        f"and pays no premium today.", s_box)]], colWidths=[W])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), tint), ("LINEBEFORE", (0, 0), (0, -1), 3, navy),
                             ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                             ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story.append(box)

    P("The exposure", s_h)
    P(f"The company has invoiced a US customer {usd_txt}, payable in six months (mid-June 2027). Its costs are in "
      f"euros, so what matters is how many euros the dollars buy on the day they arrive. At today's spot of "
      f"{m.spot:.4f} the receivable is worth {eur(r['spot_value'])}. <b>Every 1-cent rise in EUR/USD costs the "
      f"company about {eur(r['sens_per_cent'])}.</b>")
    P(f"Left unhedged, the outcome is wide. Using the market's own pricing (forward as the centre, {m.vol:.0%} implied "
      f"volatility), there is a 1-in-20 chance the company receives {eur(unh['p5'])} or less: "
      f"{eur(fwd_val - unh['p5'])} below the forward rate. The euro has fallen against the dollar through 2026, but a "
      f"reversal of a few cents within six months is well within normal moves.")

    P("The options compared", s_h)
    rows = [[Paragraph(h, s_cellb) for h in ["Strategy", "Cost today", "Worst case (EUR)", "Best case (EUR)",
                                              "What the client gives up"]]]
    for i, row in enumerate(strategy_rows(r)):
        cells = [c.replace("EUR ", "") if j in (2, 3) else c for j, c in enumerate(row)]
        cells = [c[0].upper() + c[1:] for c in cells]
        if i == 4:
            cells = [f"<b>{c}</b>" if j < 4 else c for j, c in enumerate(cells)]
        rows.append([Paragraph(c, s_cell) for c in cells])
    t = Table(rows, colWidths=[W * 0.30, W * 0.13, W * 0.16, W * 0.15, W * 0.26])
    t.setStyle(TableStyle(table_style + [("BACKGROUND", (0, -1), (-1, -1), tint)]))
    story.append(t)
    story.append(Spacer(1, 3))
    P("* Unhedged has no hard floor; the figure is the 5th-percentile outcome. All other worst and best cases are "
      f"contractual. Option premium converted at spot; at maturity it is worth {eur(r['premium'])} including interest.",
      s_small)

    P(f"Why {share:.0%} / {1 - share:.0%}", s_h)
    bullets([
        f"<b>Certainty where it matters.</b> {share:.0%} of the receivable is fixed at {m.forward:.4f}, so the budget "
        f"has a known base of {eur(fwd_val * share)}.",
        f"<b>Room to benefit.</b> If the dollar keeps strengthening, the collar part still gains down to {r['floor']:.4f}.",
        "<b>No cash out today.</b> Both instruments are zero-cost, which matters for a company managing working capital.",
        "<b>Easy to adjust.</b> The split can move towards the forward if the company's budget rate is close to "
        "today's forward.",
    ])

    story.append(PageBreak())
    items = [Paragraph("What the company receives at each rate", s_h), Paragraph(
        f"The forward is flat: certain, but with no upside. The option protects at {r['cap']:.4f} and keeps all of the "
        f"upside, but its premium shifts the whole line down. The collar protects at the same level for free, in "
        f"exchange for giving up gains below {r['floor']:.4f}. The recommended mix sits between the forward and the "
        f"collar.", s_b), Image(str(REPORTS / "payoff.png"), width=W, height=W * 4.4 / 9)]
    story.append(KeepTogether(items))
    items = [Paragraph("How wide the range of outcomes is", s_h), Paragraph(
        f"200,000 simulated EUR/USD paths priced off the market (no house view). The recommended mix narrows the 90% "
        f"range from {k(unh['p95'] - unh['p5'])} unhedged to {k(rec['p95'] - rec['p5'])}, while its median "
        f"({eur(rec['median'])}) stays within {eur(abs(rec['median'] - fwd_val))} of the forward.", s_b),
        Image(str(REPORTS / "range.png"), width=W, height=W * 3.4 / 9)]
    story.append(KeepTogether(items))

    story.append(PageBreak())
    P("How the prices are built", s_h)
    P("The pricing uses standard International Finance relationships, so every number can be checked by hand.")
    P(f"<b>1. Forward rate: covered interest parity.</b> With 6-month rates of {m.r_usd:.2%} in USD and "
      f"{m.r_eur:.2%} in EUR:")
    P(f"F = S × (1 + i<sub>USD</sub> × T) / (1 + i<sub>EUR</sub> × T) = {m.spot:.4f} × (1 + {m.r_usd:.4f} × {m.t}) / "
      f"(1 + {m.r_eur:.5f} × {m.t}) = <b>{m.forward:.4f}</b>", s_bul)
    P(f"The forward is above spot because dollar rates are higher than euro rates. Locking it in gives {eur(fwd_val)}, "
      f"{eur(r['spot_value'] - fwd_val)} less than today's spot value. This is the interest-rate difference, not a fee.")
    P(f"<b>2. Cross-check: money-market hedge.</b> Borrow the present value of {usd_txt}, convert it at spot, deposit "
      f"the euros for six months. The result is {eur(r['mmh_value'])}: the same as the forward, as covered interest "
      f"parity requires.")
    P(f"<b>3. Options: Garman–Kohlhagen.</b> The EUR call (USD put) at {r['cap']:.4f} costs "
      f"{r['call_px'] * 1e4:.1f} USD pips per euro, using {m.vol:.0%} volatility. The collar's sold put strike, "
      f"{r['floor']:.4f}, is solved so that the put premium exactly pays for the call.")

    P("Market data and assumptions", s_h)
    mrows = [[Paragraph(h, s_cellb) for h in ["Input", "Value", "Source"]]]
    for name, val, src in [("EUR/USD spot", f"{m.spot:.4f}", md.SOURCES[0]),
                           ("6-month EUR rate (Euribor)", f"{m.r_eur:.3%}", md.SOURCES[1]),
                           ("6-month USD rate (Treasury bill)", f"{m.r_usd:.2%}", md.SOURCES[2]),
                           ("6-month EUR/USD implied volatility", f"{m.vol:.0%}", None)]:
        s = f'<link href="{src[1]}" color="{STEEL}"><u>{src[0]}</u></link>' if src else "Assumption: replace with a dealer quote"
        mrows.append([Paragraph(name, s_cell), Paragraph(val, s_cell), Paragraph(s, s_cell)])
    mt = Table(mrows, colWidths=[W * 0.34, W * 0.12, W * 0.54])
    mt.setStyle(TableStyle(table_style))
    story.append(mt)
    story.append(Spacer(1, 4))
    bullets([
        "Prices are mid-market. A bank's executable quote adds a margin, so worst cases would be slightly lower.",
        "The Treasury bill yield stands in for the USD money-market rate; an interbank USD rate would move the forward "
        "by a few pips.",
        "The receivable is assumed certain. If the customer might pay late or less, the forward should cover only the "
        "firm part, or be set up as a window forward.",
        "The simulation is risk-neutral: it shows the range the market prices, not a forecast.",
    ])
    P("Next steps", s_h)
    bullets([
        "Confirm the payment date, the company's budget rate and its credit line for FX trades.",
        "Request live quotes for the forward and the collar, then agree the split.",
        "Book both trades together and set a reminder two weeks before maturity.",
    ])
    story.append(Spacer(1, 6))
    P("Illustrative case study built as a student project. The client is fictional and nothing here is investment "
      "advice. Code: github.com/Lupikkkk/fx-hedging-proposal; every figure reproduces with python main.py.", s_small)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(reg, 8.5)
        canvas.setFillColor(colors.HexColor(MUTED))
        canvas.drawString(18 * mm, 10 * mm, f"FX hedging proposal · {usd_txt} receivable · illustrative case")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, str(doc.page))
        canvas.restoreState()

    path = REPORTS / "fx_hedging_proposal.pdf"
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=18 * mm, title="FX hedging proposal", author="Artem Lubkivskyi"
                      ).build(story, onFirstPage=footer, onLaterPages=footer)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usd", type=float, default=md.USD_RECEIVABLE, help="USD receivable")
    ap.add_argument("--cap", type=float, default=md.CAP_STRIKE, help="worst EUR/USD rate accepted (option and collar)")
    ap.add_argument("--vol", type=float, default=md.VOL, help="EUR/USD implied volatility")
    ap.add_argument("--forward-share", type=float, default=0.5, help="share hedged with the forward")
    a = ap.parse_args()

    REPORTS.mkdir(exist_ok=True)
    r = run(usd=a.usd, cap=a.cap, vol=a.vol, forward_share=a.forward_share)
    m = r["mkt"]
    print(f"Forward {m.forward:.4f} | collar {r['floor']:.4f}-{r['cap']:.4f} | option premium {eur(r['premium_today'])}")
    for row in strategy_rows(r):
        print(f"  {row[0]:45s} worst {row[2]:>18s}   best {row[3]:>15s}")

    setup_matplotlib()
    chart_payoff(r, REPORTS / "payoff.png")
    chart_range(r, REPORTS / "range.png")
    write_csvs(r)
    write_summary(r)
    print(f"Wrote {build_pdf(r)} and reports/summary.md")


if __name__ == "__main__":
    main()
