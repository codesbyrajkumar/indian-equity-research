from models import IndianCompanyInput


def safe_div(num: float, den: float) -> float | None:
    if den is None or den == 0:
        return None
    return num / den


def compute_cagr(start_val: float, end_val: float, years: int) -> float | None:
    if years <= 0 or start_val <= 0 or end_val <= 0:
        return None
    return (end_val / start_val) ** (1 / years) - 1


def _run_dcf_case(
    projected_fcfs: list[float],
    cash_cr: float,
    debt_cr: float,
    shares_cr: float,
    wacc: float,
    terminal_growth: float,
) -> dict | None:
    if wacc <= terminal_growth + 0.005 or shares_cr <= 0:
        return None

    pv_fcfs = [fcf / ((1 + wacc) ** i) for i, fcf in enumerate(projected_fcfs, start=1)]
    terminal_value = (projected_fcfs[-1] * (1 + terminal_growth)) / (wacc - terminal_growth)
    pv_terminal_value = terminal_value / ((1 + wacc) ** len(projected_fcfs))

    implied_ev = sum(pv_fcfs) + pv_terminal_value
    implied_equity_val = implied_ev + cash_cr - debt_cr
    implied_price = max(0.0, implied_equity_val / shares_cr)

    return {
        "sum_pv_fcf": sum(pv_fcfs),
        "terminal_value": terminal_value,
        "pv_terminal_value": pv_terminal_value,
        "implied_ev_cr": implied_ev,
        "implied_equity_cr": implied_equity_val,
        "implied_share_price": implied_price,
    }


def analyze_indian_company(company: IndianCompanyInput) -> dict:
    history = sorted(company.historical_financials, key=lambda x: x.fiscal_year)
    latest = history[-1]
    prior = history[-2]
    oldest = history[0]
    span = latest.fiscal_year - oldest.fiscal_year

    # Core derived metrics (₹ Crores)
    gross_profit = latest.revenue - latest.cogs
    ebitda = latest.operating_income + latest.depreciation_amortization
    fcf = latest.operating_cash_flow - latest.capex
    prior_fcf = prior.operating_cash_flow - prior.capex
    oldest_fcf = oldest.operating_cash_flow - oldest.capex

    ebt = latest.net_income + latest.tax_expense
    eff_tax_rate = safe_div(latest.tax_expense, ebt) or 0.2517  # India Section 115BAA corporate tax ~25.17%
    eff_tax_rate = max(0.05, min(eff_tax_rate, 0.45))

    nopat = latest.operating_income * (1 - eff_tax_rate)
    capital_employed = latest.total_debt + latest.shareholders_equity - latest.cash_and_equivalents
    net_debt = latest.total_debt - latest.cash_and_equivalents

    mkt = company.market_data
    market_cap_cr = mkt.share_price * mkt.shares_outstanding_cr
    enterprise_value_cr = market_cap_cr + net_debt

    # 1. Financial Ratios
    ratios = {
        "profitability": {
            "Gross Margin": safe_div(gross_profit, latest.revenue),
            "EBITDA Margin": safe_div(ebitda, latest.revenue),
            "Operating (EBIT) Margin": safe_div(latest.operating_income, latest.revenue),
            "Net Profit (PAT) Margin": safe_div(latest.net_income, latest.revenue),
            "Return on Equity (ROE)": safe_div(latest.net_income, latest.shareholders_equity),
            "Return on Capital Employed (ROCE / ROIC)": safe_div(nopat, capital_employed),
        },
        "liquidity_solvency": {
            "Current Ratio": safe_div(latest.current_assets, latest.current_liabilities),
            "Quick Ratio": safe_div(latest.current_assets - latest.inventory, latest.current_liabilities),
            "Debt-to-Equity": safe_div(latest.total_debt, latest.shareholders_equity),
            "Net Debt / EBITDA": safe_div(net_debt, ebitda),
            "Interest Coverage (EBIT / Interest)": safe_div(latest.operating_income, latest.interest_expense),
        },
        "cash_flow": {
            "Operating Cash Flow (₹ Cr)": latest.operating_cash_flow,
            "Capital Expenditure (₹ Cr)": latest.capex,
            "Free Cash Flow (₹ Cr)": fcf,
            "FCF Margin": safe_div(fcf, latest.revenue),
            "FCF Conversion (FCF / PAT)": safe_div(fcf, latest.net_income),
        },
        "valuation_multiples": {
            "Market Cap (₹ Cr)": market_cap_cr,
            "Enterprise Value (₹ Cr)": enterprise_value_cr,
            "Trailing P/E": safe_div(market_cap_cr, latest.net_income),
            "Price-to-Book (P/B)": safe_div(market_cap_cr, latest.shareholders_equity),
            "EV / EBITDA": safe_div(enterprise_value_cr, ebitda),
            "EV / Revenue": safe_div(enterprise_value_cr, latest.revenue),
            "Price / FCF": safe_div(market_cap_cr, fcf),
            "FCF Yield": safe_div(fcf, market_cap_cr),
            "Dividend Yield": mkt.dividend_yield,
        },
    }

    # 2. Growth Analysis
    growth = {
        "Revenue YoY": safe_div(latest.revenue - prior.revenue, abs(prior.revenue)),
        "EBITDA / EBIT YoY": safe_div(latest.operating_income - prior.operating_income, abs(prior.operating_income)),
        "Net Profit (PAT) YoY": safe_div(latest.net_income - prior.net_income, abs(prior.net_income)),
        "Free Cash Flow YoY": safe_div(fcf - prior_fcf, abs(prior_fcf)),
        f"Revenue CAGR ({span}Y)": compute_cagr(oldest.revenue, latest.revenue, span),
        f"EBIT CAGR ({span}Y)": compute_cagr(oldest.operating_income, latest.operating_income, span),
        f"PAT CAGR ({span}Y)": compute_cagr(oldest.net_income, latest.net_income, span),
        f"FCF CAGR ({span}Y)": compute_cagr(oldest_fcf, fcf, span),
        "EBIT Margin Expansion (bps)": (
            (safe_div(latest.operating_income, latest.revenue) or 0.0)
            - (safe_div(prior.operating_income, prior.revenue) or 0.0)
        ) * 10000,
    }

    # 3. India CAPM & WACC
    cost_of_equity = mkt.risk_free_rate + mkt.beta * mkt.equity_risk_premium
    after_tax_cod = mkt.cost_of_debt_pretax * (1 - eff_tax_rate)
    total_cap = market_cap_cr + latest.total_debt
    eq_weight = safe_div(market_cap_cr, total_cap) or 1.0
    debt_weight = safe_div(latest.total_debt, total_cap) or 0.0
    wacc = (eq_weight * cost_of_equity) + (debt_weight * after_tax_cod)

    implied_g = None
    if fcf > 0 and enterprise_value_cr > 0:
        implied_g = (enterprise_value_cr * wacc - fcf) / (enterprise_value_cr + fcf)

    # 4. 5-Year Discounted Cash Flow (DCF) Model
    cfg = mkt.dcf_params
    ebit_margin = cfg.target_ebit_margin if cfg.target_ebit_margin is not None else (safe_div(latest.operating_income, latest.revenue) or 0.15)
    da_pct = cfg.da_pct_revenue if cfg.da_pct_revenue is not None else (safe_div(latest.depreciation_amortization, latest.revenue) or 0.03)
    capex_pct = cfg.capex_pct_revenue if cfg.capex_pct_revenue is not None else (safe_div(latest.capex, latest.revenue) or 0.04)

    projections = []
    prev_rev = latest.revenue
    for idx, g_rate in enumerate(cfg.revenue_growth_rates, start=1):
        proj_fy = latest.fiscal_year + idx
        proj_rev = prev_rev * (1 + g_rate)
        proj_ebit = proj_rev * ebit_margin
        proj_nopat = proj_ebit * (1 - eff_tax_rate)
        proj_da = proj_rev * da_pct
        proj_capex = proj_rev * capex_pct
        delta_nwc = (proj_rev - prev_rev) * cfg.nwc_pct_revenue_change
        proj_fcf = proj_nopat + proj_da - proj_capex - delta_nwc
        pv_fcf = proj_fcf / ((1 + wacc) ** idx)

        projections.append({
            "fiscal_year": proj_fy,
            "revenue_growth": g_rate,
            "revenue": proj_rev,
            "ebit": proj_ebit,
            "nopat": proj_nopat,
            "da": proj_da,
            "capex": proj_capex,
            "delta_nwc": delta_nwc,
            "fcf": proj_fcf,
            "pv_fcf": pv_fcf,
        })
        prev_rev = proj_rev

    proj_fcfs = [p["fcf"] for p in projections]
    base_dcf = _run_dcf_case(
        projected_fcfs=proj_fcfs,
        cash_cr=latest.cash_and_equivalents,
        debt_cr=latest.total_debt,
        shares_cr=mkt.shares_outstanding_cr,
        wacc=wacc,
        terminal_growth=mkt.terminal_growth_rate,
    )

    implied_price = base_dcf["implied_share_price"] if base_dcf else None
    upside = safe_div(implied_price - mkt.share_price, mkt.share_price) if implied_price is not None else None

    # 5. Sensitivity Matrix (WACC vs. Terminal Growth Rate -> Implied Share Price in ₹)
    wacc_grid = [max(0.05, wacc + d) for d in (-0.01, -0.005, 0.0, 0.005, 0.01)]
    tg_grid = [max(0.01, mkt.terminal_growth_rate + d) for d in (-0.01, -0.005, 0.0, 0.005, 0.01)]

    sensitivity_matrix = []
    for w_val in wacc_grid:
        row_cells = {}
        for tg_val in tg_grid:
            res = _run_dcf_case(
                projected_fcfs=proj_fcfs,
                cash_cr=latest.cash_and_equivalents,
                debt_cr=latest.total_debt,
                shares_cr=mkt.shares_outstanding_cr,
                wacc=w_val,
                terminal_growth=tg_val,
            )
            row_cells[f"{tg_val:.2%}"] = res["implied_share_price"] if res else None
        sensitivity_matrix.append({"wacc": f"{w_val:.2%}", "prices": row_cells})

    valuation_assumptions = {
        "Cost of Equity (India CAPM)": cost_of_equity,
        "After-Tax Cost of Debt": after_tax_cod,
        "Effective Tax Rate": eff_tax_rate,
        "Capital Structure (Equity / Debt)": f"{eq_weight:.1%} / {debt_weight:.1%}",
        "Estimated WACC": wacc,
        "Projected EBIT Margin": ebit_margin,
        "Terminal Growth Rate": mkt.terminal_growth_rate,
        "Market-Implied Perpetual FCF Growth": implied_g,
    }

    return {
        "latest_fy": latest.fiscal_year,
        "years_analyzed": [h.fiscal_year for h in history],
        "historical_table": [h.model_dump() for h in history],
        "ratios": ratios,
        "growth": growth,
        "valuation_assumptions": valuation_assumptions,
        "dcf": {
            "projections": projections,
            "base_case": base_dcf,
            "current_share_price": mkt.share_price,
            "implied_share_price": implied_price,
            "implied_upside": upside,
            "tg_headers": [f"{tg:.2%}" for tg in tg_grid],
            "sensitivity_matrix": sensitivity_matrix,
        },
    }