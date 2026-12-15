import json
import pandas as pd
import streamlit as st

from models import IndianCompanyInput
from india_data import POPULAR_INDIAN_STOCKS, search_indian_equities, fetch_indian_stock
from engine import analyze_indian_company
from insights import generate_research_insights
from pdf_generator import generate_markdown_report, generate_pdf_bytes, fmt

st.set_page_config(
    page_title="Indian Equity Research Generator",
    page_icon="🇮🇳",
    layout="wide",
)

st.title("🇮🇳 Indian Equity Research Report Generator")
st.caption("Live NSE / BSE Financial Extractor • ₹ Crores Fundamental & 5-Year DCF Engine • Institutional PDF Export")


@st.cache_data(ttl=3600, show_spinner=False)
def cached_search(query: str) -> list[dict]:
    return search_indian_equities(query)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_fetch(symbol: str) -> dict:
    return fetch_indian_stock(symbol)


# Top Stock Selection Bar
col_search, col_preset = st.columns([2, 1])
with col_search:
    search_text = st.text_input(
        "🔍 Search Any Indian Stock (Name or NSE/BSE Symbol)",
        placeholder="e.g., Reliance, Tata Motors, HDFC Bank, Infosys, Zomato, Trent",
    )
with col_preset:
    preset_label = st.selectbox(
        "Or Pick a Nifty 50 Stock",
        list(POPULAR_INDIAN_STOCKS.keys()),
    )

active_symbol = POPULAR_INDIAN_STOCKS[preset_label]
if search_text.strip():
    with st.spinner("Searching NSE & BSE listings..."):
        matches = cached_search(search_text)
    if matches:
        match_map = {f"{m['name']} ({m['symbol']} • {m['exchange']})": m["symbol"] for m in matches}
        chosen = st.selectbox("Select Matched NSE/BSE Company", list(match_map.keys()))
        active_symbol = match_map[chosen]
    else:
        st.warning("No NSE/BSE stock matched that query. Showing selected Nifty 50 stock instead.")

# Fetch Live Indian Stock Financials
try:
    with st.spinner(f"Fetching live statements & market data for {active_symbol}..."):
        stock_data = cached_fetch(active_symbol)
except Exception as err:
    st.error(f"Failed to fetch data for {active_symbol}: {err}")
    st.stop()

# Sidebar: Valuation & DCF Controls
with st.sidebar:
    st.header("⚙️ India CAPM & DCF Controls")
    mkt = stock_data["market_data"]

    share_price = st.number_input("Current Share Price (₹)", value=float(mkt["share_price"]), min_value=0.1, step=5.0)
    beta = st.number_input("Stock Beta", value=float(mkt["beta"]), min_value=0.1, max_value=3.0, step=0.05)
    rf_rate = st.number_input("10Y India G-Sec Yield (%)", value=float(mkt["risk_free_rate"]) * 100, step=0.1) / 100
    erp = st.number_input("India Equity Risk Premium (%)", value=float(mkt["equity_risk_premium"]) * 100, step=0.1) / 100
    cod_pretax = st.number_input("Pre-Tax Cost of Debt (%)", value=float(mkt["cost_of_debt_pretax"]) * 100, step=0.1) / 100
    term_growth = st.number_input("Terminal Growth Rate (%)", value=float(mkt["terminal_growth_rate"]) * 100, step=0.1) / 100

    st.subheader("5-Year Revenue Growth (%)")
    default_g = mkt["dcf_params"]["revenue_growth_rates"]
    rev_growth_rates = [
        st.number_input(f"Year {i+1} Growth (%)", value=float(default_g[i]) * 100, step=0.5) / 100
        for i in range(5)
    ]

    st.divider()
    st.header("🤖 Optional AI Prose")
    gemini_key = st.text_input(
        "Gemini API Key (optional)",
        type="password",
        help="Leave blank to use the built-in deterministic institutional screening engine.",
    )

# Optional Manual Table Adjustment Expander
with st.expander("✏️ Inspect / Override Historical Statements (₹ Crores)", expanded=False):
    hist_df = pd.DataFrame(stock_data["historical_financials"])
    edited_hist_df = st.data_editor(hist_df, num_rows="dynamic", use_container_width=True)

# Run Validation, Financial Analysis & PDF Generation
try:
    clean_records = edited_hist_df.dropna(subset=["fiscal_year", "revenue"]).to_dict(orient="records")
    payload = {
        "company_name": stock_data["company_name"],
        "symbol": stock_data["symbol"],
        "exchange": stock_data["exchange"],
        "sector": stock_data["sector"],
        "industry": stock_data["industry"],
        "business_summary": stock_data["business_summary"],
        "market_data": {
            "share_price": share_price,
            "shares_outstanding_cr": mkt["shares_outstanding_cr"],
            "beta": beta,
            "fifty_two_week_high": mkt["fifty_two_week_high"],
            "fifty_two_week_low": mkt["fifty_two_week_low"],
            "dividend_yield": mkt["dividend_yield"],
            "risk_free_rate": rf_rate,
            "equity_risk_premium": erp,
            "cost_of_debt_pretax": cod_pretax,
            "terminal_growth_rate": term_growth,
            "dcf_params": {
                "revenue_growth_rates": rev_growth_rates,
                "nwc_pct_revenue_change": 0.02,
            },
        },
        "historical_financials": clean_records,
    }

    company = IndianCompanyInput(**payload)
    metrics = analyze_indian_company(company)
    insights = generate_research_insights(company, metrics, gemini_api_key=gemini_key or None)
    md_report = generate_markdown_report(company, metrics, insights)
    pdf_bytes = generate_pdf_bytes(md_report)

except Exception as exc:
    st.error(f"Analysis error: {exc}")
    st.stop()

# Header Banner & Key KPI Cards
st.subheader(f"{company.company_name} ({company.symbol} • {company.exchange})")
st.caption(f"Sector: {company.sector} | Industry: {company.industry} | Model Stance: **{insights['stance']}**")

dcf = metrics["dcf"]
val = metrics["ratios"]["valuation_multiples"]
prof = metrics["ratios"]["profitability"]

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("CMP (₹)", f"₹{share_price:,.2f}")
if dcf.get("implied_share_price") is not None:
    k2.metric(
        "DCF Fair Value",
        f"₹{dcf['implied_share_price']:,.2f}",
        delta=f"{dcf['implied_upside']:+.1%}",
    )
else:
    k2.metric("DCF Fair Value", "N/A")
k3.metric("Market Cap", f"₹{val['Market Cap (₹ Cr)']:,.0f} Cr")
k4.metric("Trailing P/E", fmt(val["Trailing P/E"], "mult"))
k5.metric("EV / EBITDA", fmt(val["EV / EBITDA"], "mult"))
k6.metric("ROCE / ROIC", fmt(prof["Return on Capital Employed (ROCE / ROIC)"], "pct"))

# Download Buttons
file_slug = company.symbol.lower().replace(".", "_")
b1, b2, b3, _ = st.columns([1.2, 1.2, 1.2, 2.4])
b1.download_button(
    label="⬇️ Download Research PDF",
    data=pdf_bytes,
    file_name=f"{file_slug}_equity_research.pdf",
    mime="application/pdf",
    type="primary",
)
b2.download_button(
    label="⬇️ Download Markdown (.md)",
    data=md_report,
    file_name=f"{file_slug}_equity_research.md",
    mime="text/markdown",
)
b3.download_button(
    label="⬇️ Download Data (.json)",
    data=json.dumps(payload, indent=2),
    file_name=f"{file_slug}_financials.json",
    mime="application/json",
)

st.divider()

# Report & Model Tabs
tab_report, tab_dcf, tab_ratios = st.tabs([
    "📄 Institutional Research Report",
    "📈 5-Year DCF & Sensitivity Matrix",
    "🔢 Financial Ratios & Growth",
])

with tab_report:
    st.markdown(md_report)

with tab_dcf:
    st.subheader("5-Year Unlevered Free Cash Flow Projections (₹ Crores)")
    proj_df = pd.DataFrame(dcf["projections"])
    disp = proj_df.copy()
    disp["fiscal_year"] = disp["fiscal_year"].apply(lambda y: f"FY{y}E")
    disp["revenue_growth"] = disp["revenue_growth"].apply(lambda x: f"{x:.1%}")
    for c in ["revenue", "ebit", "nopat", "da", "capex", "delta_nwc", "fcf", "pv_fcf"]:
        disp[c] = disp[c].apply(lambda x: f"₹{x:,.1f}")
    disp.columns = [
        "Fiscal Year", "Rev Growth", "Revenue", "EBIT", "NOPAT",
        "D&A", "CapEx", "Δ NWC", "Unlevered FCF", "PV of FCF",
    ]
    st.dataframe(disp, use_container_width=True, hide_index=True)

    st.subheader("Sensitivity Matrix: Implied Share Price (₹) — WACC vs. Terminal Growth")
    sens_rows = []
    for r in dcf["sensitivity_matrix"]:
        row_dict = {"WACC \\ Terminal Growth": r["wacc"]}
        for tg in dcf["tg_headers"]:
            p = r["prices"][tg]
            row_dict[tg] = f"₹{p:,.2f}" if p is not None else "N/A"
        sens_rows.append(row_dict)
    st.dataframe(pd.DataFrame(sens_rows), use_container_width=True, hide_index=True)

with tab_ratios:
    c_left, c_right = st.columns(2)
    with c_left:
        st.subheader("Profitability & Cash Flow")
        st.json({**metrics["ratios"]["profitability"], **metrics["ratios"]["cash_flow"]})
    with c_right:
        st.subheader("Solvency, Valuation & Growth")
        st.json({
            **metrics["ratios"]["liquidity_solvency"],
            **metrics["ratios"]["valuation_multiples"],
            **metrics["growth"],
        })