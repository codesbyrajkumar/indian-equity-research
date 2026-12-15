import json
import os
from models import IndianCompanyInput


def generate_research_insights(
    company: IndianCompanyInput,
    metrics: dict,
    gemini_api_key: str | None = None,
) -> dict:
    prof = metrics["ratios"]["profitability"]
    solv = metrics["ratios"]["liquidity_solvency"]
    cf = metrics["ratios"]["cash_flow"]
    val = metrics["ratios"]["valuation_multiples"]
    growth = metrics["growth"]
    assumptions = metrics["valuation_assumptions"]
    dcf = metrics["dcf"]

    strengths = []
    risks = []

    roce = prof.get("Return on Capital Employed (ROCE / ROIC)")
    wacc = assumptions["Estimated WACC"]
    if roce is not None and roce > wacc + 0.03:
        strengths.append(
            f"**Superior Capital Efficiency:** ROCE of {roce:.1%} comfortably exceeds WACC ({wacc:.1%}), demonstrating strong economic value creation."
        )
    elif roce is not None and roce < wacc:
        risks.append(
            f"**Sub-WACC Capital Returns:** ROCE of {roce:.1%} trails estimated WACC ({wacc:.1%}), limiting economic profit."
        )

    rev_yoy = growth.get("Revenue YoY")
    if rev_yoy is not None and rev_yoy > 0.12:
        strengths.append(
            f"**Robust Revenue Momentum:** Top-line expanded {rev_yoy:.1%} YoY in FY{metrics['latest_fy']}, outpacing nominal GDP growth."
        )
    elif rev_yoy is not None and rev_yoy < 0.04:
        risks.append(
            f"**Top-Line Growth Moderation:** Revenue growth slowed to {rev_yoy:.1%} YoY in FY{metrics['latest_fy']}."
        )

    margin_bps = growth.get("EBIT Margin Expansion (bps)", 0.0)
    if margin_bps > 100:
        strengths.append(
            f"**Operating Leverage:** EBIT margin expanded by {margin_bps:.0f} bps YoY, reflecting pricing power and cost discipline."
        )
    elif margin_bps < -100:
        risks.append(
            f"**Margin Compression:** EBIT margin contracted by {abs(margin_bps):.0f} bps YoY due to input cost or competitive pressures."
        )

    fcf_conv = cf.get("FCF Conversion (FCF / PAT)")
    if fcf_conv is not None and fcf_conv >= 0.85:
        strengths.append(
            f"**Strong Cash Generation:** FCF conversion of {fcf_conv:.1%} confirms reported PAT is backed by real cash inflows."
        )
    elif fcf_conv is not None and fcf_conv < 0.55:
        risks.append(
            f"**Elevated Capital / Working Capital Intensity:** FCF conversion stands at {fcf_conv:.1%}, weighing on near-term cash yield."
        )

    nd_ebitda = solv.get("Net Debt / EBITDA")
    if nd_ebitda is not None and nd_ebitda < 1.0:
        strengths.append(
            f"**Healthy Balance Sheet:** Net Debt/EBITDA of {nd_ebitda:.2f}x provides ample headroom for organic capex or dividends."
        )
    elif nd_ebitda is not None and nd_ebitda > 3.0:
        risks.append(
            f"**Elevated Financial Leverage:** Net Debt/EBITDA of {nd_ebitda:.2f}x increases sensitivity to INR interest rate cycles."
        )

    pe = val.get("Trailing P/E")
    if pe is not None and pe > 45.0:
        risks.append(
            f"**Rich Valuation Multiple:** Trading at {pe:.1f}x trailing P/E leaves a narrow margin of safety if earnings growth decelerates."
        )

    if not strengths:
        strengths.append("**Established Market Presence:** Positive operating cash flows and entrenched domestic scale in the sector.")
    if not risks:
        risks.append("**Macro & Regulatory Sensitivity:** Exposed to domestic demand cycles, input inflation, and sector regulation.")

    # Stance Badge based on DCF Upside
    upside = dcf.get("implied_upside")
    if upside is None:
        stance = "NEUTRAL (DCF N/A)"
    elif upside >= 0.15:
        stance = "ACCUMULATE / BUY"
    elif upside >= -0.05:
        stance = "HOLD / NEUTRAL"
    else:
        stance = "REDUCE / CAUTIOUS"

    implied_g = assumptions.get("Market-Implied Perpetual FCF Growth")
    implied_g_text = (
        f"At the current Enterprise Value of ₹{val['Enterprise Value (₹ Cr)']:,.1f} Cr, the market implies a perpetual FCF growth rate of **{implied_g:.2%}** "
        f"against our terminal growth assumption of **{assumptions['Terminal Growth Rate']:.2%}**."
        if implied_g is not None
        else "Market-implied perpetual growth is not meaningful due to negative trailing Free Cash Flow."
    )

    dcf_sentence = ""
    if dcf.get("implied_share_price") is not None:
        direction = "upside" if upside >= 0 else "downside"
        dcf_sentence = (
            f" Our 5-year DCF model indicates an intrinsic value of **₹{dcf['implied_share_price']:,.2f}** per share, "
            f"implying **{abs(upside):.1%} {direction}** from the current market price of **₹{dcf['current_share_price']:,.2f}**."
        )

    valuation_commentary = (
        f"Our valuation uses an INR WACC of **{wacc:.2%}** (Cost of Equity: {assumptions['Cost of Equity (India CAPM)']:.2%}, "
        f"After-Tax Cost of Debt: {assumptions['After-Tax Cost of Debt']:.2%}). {implied_g_text}{dcf_sentence}"
    )

    api_key = gemini_api_key or os.getenv("GEMINI_API_KEY")
    if api_key:
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            prompt = f"""
            Act as a senior Indian institutional equity research analyst (like Motilal Oswal or Kotak Institutional Equities).
            Analyze {company.company_name} ({company.symbol} on {company.exchange}, Sector: {company.sector}).
            Business Summary: {company.business_summary}
            Computed Metrics & 5Y DCF (in INR Crores): {json.dumps(metrics, indent=2)}

            Return ONLY valid JSON with three keys:
            - "strengths": list of 4 concise bullet strings with bold lead-ins
            - "risks": list of 4 concise bullet strings with bold lead-ins
            - "valuation_commentary": 2-paragraph institutional valuation synthesis referencing INR Crores, P/E, EV/EBITDA, WACC, and DCF fair value.
            """
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            cleaned = resp.text.strip().removeprefix("```json").removesuffix("```").strip()
            parsed = json.loads(cleaned)
            return {
                "stance": stance,
                "strengths": parsed.get("strengths", strengths),
                "risks": parsed.get("risks", risks),
                "valuation_commentary": parsed.get("valuation_commentary", valuation_commentary),
                "mode": "AI-Augmented (Gemini)",
            }
        except Exception as exc:
            valuation_commentary += f"\n\n*(Note: Deterministic fallback used; Gemini synthesis skipped: {exc})*"

    return {
        "stance": stance,
        "strengths": strengths,
        "risks": risks,
        "valuation_commentary": valuation_commentary,
        "mode": "Deterministic Engine",
    }