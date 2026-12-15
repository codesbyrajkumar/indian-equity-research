from datetime import date
import markdown
from weasyprint import HTML
from models import IndianCompanyInput


def fmt(val, kind: str = "pct") -> str:
    if val is None:
        return "N/A"
    if isinstance(val, str):
        return val
    if kind == "pct":
        return f"{val:.2%}"
    if kind == "mult":
        return f"{val:.2f}x"
    if kind == "cr":
        return f"₹{val:,.1f}"
    if kind == "inr":
        return f"₹{val:,.2f}"
    if kind == "bps":
        return f"{val:+.0f} bps"
    return str(val)


def generate_markdown_report(company: IndianCompanyInput, metrics: dict, insights: dict) -> str:
    today = date.today().strftime("%d %b %Y")
    fy = metrics["latest_fy"]
    mkt = company.market_data
    dcf = metrics["dcf"]
    val = metrics["ratios"]["valuation_multiples"]

    target_str = (
        f"₹{dcf['implied_share_price']:,.2f} ({dcf['implied_upside']:+.1%})"
        if dcf.get("implied_share_price") is not None
        else "N/A"
    )
    range_52w = (
        f"₹{mkt.fifty_two_week_low:,.2f} – ₹{mkt.fifty_two_week_high:,.2f}"
        if (mkt.fifty_two_week_low and mkt.fifty_two_week_high)
        else "N/A"
    )

    lines = [
        f"# Equity Research Report: {company.company_name} ({company.symbol})",
        f"**Exchange:** {company.exchange} | **Sector:** {company.sector} | **Date:** {today} | **Model Stance:** {insights['stance']}",
        "",
        "---",
        "",
        "## 1. Company Overview & Market Snapshot",
        company.business_summary,
        "",
        "| Market Parameter | Value | Valuation Snapshot | Value |",
        "| :--- | ---: | :--- | ---: |",
        f"| Current Market Price (CMP) | ₹{mkt.share_price:,.2f} | Market Capitalization | {fmt(val['Market Cap (₹ Cr)'], 'cr')} Cr |",
        f"| DCF Implied Fair Value | {target_str} | Enterprise Value (EV) | {fmt(val['Enterprise Value (₹ Cr)'], 'cr')} Cr |",
        f"| 52-Week Range | {range_52w} | Trailing P/E | {fmt(val['Trailing P/E'], 'mult')} |",
        f"| Diluted Shares | {mkt.shares_outstanding_cr:,.2f} Cr | EV / EBITDA | {fmt(val['EV / EBITDA'], 'mult')} |",
        "",
        "## 2. Historical Financial Summary (₹ Crores)",
        "",
        "| Fiscal Year | Revenue | EBITDA | EBIT | PAT | Operating CF | CapEx | Free Cash Flow | Total Debt | Net Worth |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for row in metrics["historical_table"]:
        ebitda_val = row["operating_income"] + row["depreciation_amortization"]
        fcf_val = row["operating_cash_flow"] - row["capex"]
        lines.append(
            f"| FY{row['fiscal_year']} | {row['revenue']:,.1f} | {ebitda_val:,.1f} | "
            f"{row['operating_income']:,.1f} | {row['net_income']:,.1f} | "
            f"{row['operating_cash_flow']:,.1f} | {row['capex']:,.1f} | "
            f"{fcf_val:,.1f} | {row['total_debt']:,.1f} | {row['shareholders_equity']:,.1f} |"
        )

    lines.extend([
        "",
        f"## 3. Financial Ratios (FY{fy})",
        "",
        "| Category | Ratio / Metric | Value |",
        "| :--- | :--- | ---: |",
    ])

    for k, v in metrics["ratios"]["profitability"].items():
        lines.append(f"| Profitability | {k} | {fmt(v, 'pct')} |")
    for k, v in metrics["ratios"]["liquidity_solvency"].items():
        lines.append(f"| Liquidity & Solvency | {k} | {fmt(v, 'mult')} |")

    cf = metrics["ratios"]["cash_flow"]
    lines.append(f"| Cash Flow | Operating Cash Flow | {fmt(cf['Operating Cash Flow (₹ Cr)'], 'cr')} Cr |")
    lines.append(f"| Cash Flow | Free Cash Flow (FCF) | {fmt(cf['Free Cash Flow (₹ Cr)'], 'cr')} Cr |")
    lines.append(f"| Cash Flow | FCF Margin | {fmt(cf['FCF Margin'], 'pct')} |")
    lines.append(f"| Cash Flow | FCF Conversion (FCF / PAT) | {fmt(cf['FCF Conversion (FCF / PAT)'], 'pct')} |")

    for k in ["Trailing P/E", "Price-to-Book (P/B)", "EV / EBITDA", "EV / Revenue", "Price / FCF"]:
        lines.append(f"| Valuation | {k} | {fmt(val[k], 'mult')} |")
    lines.append(f"| Valuation | FCF Yield | {fmt(val['FCF Yield'], 'pct')} |")
    lines.append(f"| Valuation | Dividend Yield | {fmt(val['Dividend Yield'], 'pct')} |")

    lines.extend([
        "",
        "## 4. Growth & Margin Trajectory",
        "",
        "| Growth Metric | Performance |",
        "| :--- | ---: |",
    ])
    for k, v in metrics["growth"].items():
        kind = "bps" if "bps" in k else "pct"
        lines.append(f"| {k} | {fmt(v, kind)} |")

    lines.extend([
        "",
        "## 5. Key Investment Strengths",
        "",
    ])
    for s in insights["strengths"]:
        lines.append(f"- {s}")

    lines.extend([
        "",
        "## 6. Key Risks & Headwinds",
        "",
    ])
    for r in insights["risks"]:
        lines.append(f"- {r}")

    lines.extend([
        "",
        "## 7. Valuation Assumptions & 5-Year DCF Model",
        "",
        "### Cost of Capital & Key Assumptions",
        "",
        "| Parameter | Assumption / Output |",
        "| :--- | ---: |",
    ])
    for k, v in metrics["valuation_assumptions"].items():
        kind = "str" if isinstance(v, str) else "pct"
        lines.append(f"| {k} | {fmt(v, kind)} |")

    lines.extend([
        "",
        "### 5-Year Unlevered Free Cash Flow Projections (₹ Crores)",
        "",
        "| Fiscal Year | Rev Growth | Revenue | EBIT | NOPAT | D&A | CapEx | Δ NWC | Unlevered FCF | PV of FCF |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for p in dcf["projections"]:
        lines.append(
            f"| FY{p['fiscal_year']}E | {fmt(p['revenue_growth'], 'pct')} | "
            f"{p['revenue']:,.1f} | {p['ebit']:,.1f} | {p['nopat']:,.1f} | "
            f"{p['da']:,.1f} | {p['capex']:,.1f} | {p['delta_nwc']:,.1f} | "
            f"{p['fcf']:,.1f} | {p['pv_fcf']:,.1f} |"
        )

    if dcf.get("base_case"):
        bc = dcf["base_case"]
        latest_bs = company.historical_financials[-1]
        lines.extend([
            "",
            "### DCF Valuation Bridge",
            "",
            "| Component | Value |",
            "| :--- | ---: |",
            f"| Cumulative PV of 5-Year FCF | ₹{bc['sum_pv_fcf']:,.1f} Cr |",
            f"| Terminal Value (Gordon Growth) | ₹{bc['terminal_value']:,.1f} Cr |",
            f"| PV of Terminal Value | ₹{bc['pv_terminal_value']:,.1f} Cr |",
            f"| **Implied Enterprise Value** | **₹{bc['implied_ev_cr']:,.1f} Cr** |",
            f"| (+) Cash & Equivalents | ₹{latest_bs.cash_and_equivalents:,.1f} Cr |",
            f"| (-) Total Debt | ₹{latest_bs.total_debt:,.1f} Cr |",
            f"| **Implied Equity Value** | **₹{bc['implied_equity_cr']:,.1f} Cr** |",
            f"| **Implied Intrinsic Share Price** | **₹{bc['implied_share_price']:,.2f}** |",
        ])

    tg_headers = dcf["tg_headers"]
    lines.extend([
        "",
        "### Sensitivity Matrix: Implied Share Price (₹) — WACC vs. Terminal Growth",
        "",
        "| WACC \\ Terminal Growth | " + " | ".join(tg_headers) + " |",
        "| :--- | " + " | ".join([":---:" for _ in tg_headers]) + " |",
    ])
    for row in dcf["sensitivity_matrix"]:
        cells = [
            f"₹{row['prices'][tg]:,.2f}" if row["prices"][tg] is not None else "N/A"
            for tg in tg_headers
        ]
        lines.append(f"| **{row['wacc']}** | " + " | ".join(cells) + " |")

    lines.extend([
        "",
        "### Valuation Synthesis",
        insights["valuation_commentary"],
        "",
        "---",
        "*Disclaimer: Generated automatically for analytical and educational purposes only; not SEBI-registered investment advice.*",
    ])

    return "\n".join(lines)


def generate_pdf_bytes(markdown_text: str) -> bytes:
    html_body = markdown.markdown(markdown_text, extensions=["tables", "fenced_code"])

    styled_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  @page {{
    size: A4;
    margin: 15mm 15mm 17mm 15mm;
    @bottom-left {{
      content: "Indian Equity Research Generator • Automated Fundamental & DCF Note";
      font-family: 'DejaVu Sans', Arial, sans-serif;
      font-size: 8pt;
      color: #64748b;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: 'DejaVu Sans', Arial, sans-serif;
      font-size: 8pt;
      color: #64748b;
    }}
  }}
  body {{
    font-family: 'DejaVu Sans', Arial, sans-serif;
    font-size: 9pt;
    line-height: 1.45;
    color: #0f172a;
  }}
  h1 {{
    font-size: 16.5pt;
    color: #0f172a;
    border-bottom: 3px solid #0f766e;
    padding-bottom: 6px;
    margin-bottom: 6px;
  }}
  h2 {{
    font-size: 11.5pt;
    color: #115e59;
    margin-top: 16px;
    margin-bottom: 6px;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 3px;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 10pt;
    color: #1e293b;
    margin-top: 12px;
    margin-bottom: 4px;
    page-break-after: avoid;
  }}
  p {{
    margin: 5px 0;
  }}
  ul {{
    margin: 5px 0 9px 18px;
    padding: 0;
  }}
  li {{
    margin-bottom: 4px;
  }}
  hr {{
    border: none;
    border-top: 1px solid #cbd5e1;
    margin: 10px 0;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 8px 0 12px 0;
    font-size: 8pt;
    page-break-inside: avoid;
  }}
  th {{
    background-color: #115e59;
    color: #ffffff;
    font-weight: bold;
    padding: 5px 6px;
    border: 1px solid #115e59;
  }}
  td {{
    padding: 4.5px 6px;
    border: 1px solid #cbd5e1;
  }}
  tr:nth-child(even) td {{
    background-color: #f8fafc;
  }}
</style>
</head>
<body>
{html_body}
</body>
</html>
"""
    return HTML(string=styled_html).write_pdf()