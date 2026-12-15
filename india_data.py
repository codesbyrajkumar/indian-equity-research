import math
import pandas as pd
import yfinance as yf

CRORE = 10_000_000.0  # 1 Crore = 10^7 INR

POPULAR_INDIAN_STOCKS = {
    "Reliance Industries (RELIANCE.NS)": "RELIANCE.NS",
    "Tata Consultancy Services (TCS.NS)": "TCS.NS",
    "HDFC Bank (HDFCBANK.NS)": "HDFCBANK.NS",
    "Infosys (INFY.NS)": "INFY.NS",
    "ICICI Bank (ICICIBANK.NS)": "ICICIBANK.NS",
    "Bharti Airtel (BHARTIARTL.NS)": "BHARTIARTL.NS",
    "Larsen & Toubro (LT.NS)": "LT.NS",
    "Sun Pharmaceutical (SUNPHARMA.NS)": "SUNPHARMA.NS",
    "ITC Limited (ITC.NS)": "ITC.NS",
    "Mahindra & Mahindra (M&M.NS)": "M&M.NS",
}


def _clean(val, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        num = float(val)
        return default if (math.isnan(num) or math.isinf(num)) else num
    except (TypeError, ValueError):
        return default


def _pick(df: pd.DataFrame, row_names: list[str], col, default: float = 0.0) -> float:
    if df is None or df.empty or col not in df.columns:
        return default
    for name in row_names:
        if name in df.index:
            val = df.loc[name, col]
            if pd.notna(val):
                return _clean(val, default)
    return default


def search_indian_equities(query: str) -> list[dict]:
    """Search Indian equities across NSE (.NS) and BSE (.BO) by company name or ticker."""
    q = query.strip()
    if not q:
        return []

    results: list[dict] = []
    seen: set[str] = set()

    # 1. Direct NSE/BSE symbol probe if query looks like a ticker
    upper_q = q.upper()
    if " " not in upper_q and len(upper_q) <= 18:
        candidates = [upper_q] if upper_q.endswith((".NS", ".BO")) else [f"{upper_q}.NS", f"{upper_q}.BO"]
        for sym in candidates:
            try:
                info = yf.Ticker(sym).info or {}
                name = info.get("longName") or info.get("shortName")
                price = info.get("currentPrice") or info.get("regularMarketPrice")
                if name and price:
                    exch = "NSE" if sym.endswith(".NS") else "BSE"
                    results.append({"symbol": sym, "name": name, "exchange": exch})
                    seen.add(sym)
            except Exception:
                pass

    # 2. Keyword search via Yahoo Finance Search API
    try:
        search = yf.Search(q, max_results=15)
        for item in getattr(search, "quotes", []) or []:
            sym = item.get("symbol", "")
            qtype = item.get("quoteType", "")
            if sym.endswith((".NS", ".BO")) and qtype in ("EQUITY", "") and sym not in seen:
                exch = "NSE" if sym.endswith(".NS") else "BSE"
                name = item.get("longname") or item.get("shortname") or sym
                results.append({"symbol": sym, "name": name, "exchange": exch})
                seen.add(sym)
    except Exception:
        pass

    # Sort NSE listings ahead of BSE listings
    results.sort(key=lambda r: (0 if r["symbol"].endswith(".NS") else 1, r["symbol"]))
    return results


def fetch_indian_stock(symbol: str) -> dict:
    """Fetch annual financial statements & market data for an Indian stock in INR Crores."""
    ticker = yf.Ticker(symbol)
    info = ticker.info or {}

    inc = ticker.income_stmt
    bal = ticker.balance_sheet
    cf = ticker.cashflow

    if inc is None or inc.empty:
        raise ValueError(f"No annual income statement available on Yahoo Finance for {symbol}.")

    # Chronological fiscal years (oldest -> latest)
    cols = sorted(list(inc.columns))
    seen_years: set[int] = set()
    historical_financials: list[dict] = []

    for col in cols:
        fy = int(pd.Timestamp(col).year)
        if fy in seen_years:
            continue

        revenue = _pick(inc, ["Total Revenue", "Operating Revenue"], col) / CRORE
        if revenue <= 0:
            continue

        cogs = abs(_pick(inc, ["Cost Of Revenue", "Reconciled Cost Of Revenue"], col)) / CRORE
        interest = abs(_pick(inc, ["Interest Expense", "Interest Expense Non Operating"], col)) / CRORE
        tax = _pick(inc, ["Tax Provision"], col) / CRORE
        net_inc = _pick(inc, ["Net Income", "Net Income Common Stockholders"], col) / CRORE

        # Operating Income fallback for Banks/NBFCs where EBIT row is omitted
        ebit = _pick(inc, ["Operating Income", "EBIT"], col) / CRORE
        if ebit == 0.0:
            pretax = _pick(inc, ["Pretax Income"], col) / CRORE
            ebit = pretax if pretax != 0.0 else (net_inc + tax)

        da = (
            _pick(inc, ["Reconciled Depreciation", "Depreciation And Amortization"], col)
            or _pick(cf, ["Depreciation And Amortization", "Depreciation Amortization Depletion"], col)
        ) / CRORE

        ocf = _pick(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"], col) / CRORE
        capex = abs(_pick(cf, ["Capital Expenditure", "Purchase Of PPE"], col)) / CRORE

        cash = _pick(
            bal,
            ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
            col,
        ) / CRORE
        curr_assets = _pick(bal, ["Current Assets", "Total Assets"], col) / CRORE
        inventory = _pick(bal, ["Inventory"], col) / CRORE
        curr_liab = _pick(bal, ["Current Liabilities", "Total Liabilities Net Minority Interest"], col) / CRORE
        total_debt = _pick(bal, ["Total Debt", "Long Term Debt"], col) / CRORE
        equity = _pick(
            bal,
            ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"],
            col,
        ) / CRORE

        if curr_liab <= 0:
            curr_liab = max(1.0, curr_assets * 0.5)
        if equity <= 0:
            equity = max(1.0, total_debt * 0.5)

        seen_years.add(fy)
        historical_financials.append({
            "fiscal_year": fy,
            "revenue": round(revenue, 2),
            "cogs": round(cogs, 2),
            "operating_income": round(ebit, 2),
            "depreciation_amortization": round(da, 2),
            "interest_expense": round(interest, 2),
            "tax_expense": round(tax, 2),
            "net_income": round(net_inc, 2),
            "operating_cash_flow": round(ocf, 2),
            "capex": round(capex, 2),
            "cash_and_equivalents": round(cash, 2),
            "current_assets": round(curr_assets, 2),
            "inventory": round(inventory, 2),
            "current_liabilities": round(curr_liab, 2),
            "total_debt": round(total_debt, 2),
            "shareholders_equity": round(equity, 2),
        })

    if len(historical_financials) < 2:
        raise ValueError(f"Found fewer than 2 fiscal years of financial data for {symbol}.")

    # Market & Valuation Snapshot
    share_price = _clean(
        info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"),
        default=100.0,
    )
    raw_shares = _clean(info.get("sharesOutstanding") or info.get("impliedSharesOutstanding"))
    if raw_shares <= 0:
        mkt_cap_inr = _clean(info.get("marketCap"))
        raw_shares = (mkt_cap_inr / share_price) if (mkt_cap_inr > 0 and share_price > 0) else 10 * CRORE
    shares_cr = round(raw_shares / CRORE, 2)

    beta = max(0.45, min(_clean(info.get("beta"), default=1.0), 2.2))
    high_52w = _clean(info.get("fiftyTwoWeekHigh"), default=0.0) or None
    low_52w = _clean(info.get("fiftyTwoWeekLow"), default=0.0) or None
    div_yield = _clean(info.get("dividendYield"), default=0.0)
    if div_yield > 0.5:  # Normalize if Yahoo returns percentage (e.g., 1.45 instead of 0.0145)
        div_yield = div_yield / 100.0

    # Derive 5-year revenue growth curve from historical CAGR
    rev_start = historical_financials[0]["revenue"]
    rev_end = historical_financials[-1]["revenue"]
    span = max(1, historical_financials[-1]["fiscal_year"] - historical_financials[0]["fiscal_year"])
    hist_cagr = ((rev_end / rev_start) ** (1 / span) - 1) if (rev_start > 0 and rev_end > 0) else 0.12
    base_g = max(0.07, min(hist_cagr, 0.22))
    growth_rates = [round(max(0.06, base_g * (0.93 ** i)), 4) for i in range(5)]

    exchange = "NSE" if symbol.upper().endswith(".NS") else ("BSE" if symbol.upper().endswith(".BO") else "NSE")
    company_name = info.get("longName") or info.get("shortName") or symbol
    sector = info.get("sector") or "Indian Equities"
    industry = info.get("industry") or ""
    summary = info.get("longBusinessSummary") or (
        f"{company_name} ({symbol}) is listed on the {exchange} and operates in the {sector} sector."
    )

    return {
        "company_name": company_name,
        "symbol": symbol.upper(),
        "exchange": exchange,
        "sector": sector,
        "industry": industry,
        "business_summary": summary,
        "market_data": {
            "share_price": round(share_price, 2),
            "shares_outstanding_cr": shares_cr,
            "beta": round(beta, 2),
            "fifty_two_week_high": round(high_52w, 2) if high_52w else None,
            "fifty_two_week_low": round(low_52w, 2) if low_52w else None,
            "dividend_yield": round(div_yield, 4),
            "risk_free_rate": 0.068,
            "equity_risk_premium": 0.062,
            "cost_of_debt_pretax": 0.082,
            "terminal_growth_rate": 0.045,
            "dcf_params": {
                "revenue_growth_rates": growth_rates,
                "nwc_pct_revenue_change": 0.02,
            },
        },
        "historical_financials": historical_financials,
    }