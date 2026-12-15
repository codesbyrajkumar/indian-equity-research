from pydantic import BaseModel, Field


class AnnualFinancials(BaseModel):
    fiscal_year: int
    revenue: float = Field(..., description="Total revenue in INR Crores")
    cogs: float = Field(..., description="Cost of goods sold in INR Crores")
    operating_income: float = Field(..., description="EBIT in INR Crores")
    depreciation_amortization: float = Field(..., description="D&A in INR Crores")
    interest_expense: float = Field(..., description="Interest expense in INR Crores")
    tax_expense: float = Field(..., description="Income tax expense in INR Crores")
    net_income: float = Field(..., description="Net profit (PAT) in INR Crores")
    operating_cash_flow: float = Field(..., description="Cash flow from operations in INR Crores")
    capex: float = Field(..., description="Capital expenditure (positive number) in INR Crores")
    cash_and_equivalents: float = Field(..., description="Cash & short-term investments in INR Crores")
    current_assets: float = Field(..., description="Current assets in INR Crores")
    inventory: float = Field(default=0.0, description="Inventory in INR Crores")
    current_liabilities: float = Field(..., description="Current liabilities in INR Crores")
    total_debt: float = Field(..., description="Total debt in INR Crores")
    shareholders_equity: float = Field(..., description="Shareholders' equity in INR Crores")


class DCFParams(BaseModel):
    revenue_growth_rates: list[float] = Field(
        default=[0.14, 0.12, 0.11, 0.10, 0.09],
        min_length=5,
        max_length=5,
        description="5-year projected annual revenue growth rates",
    )
    target_ebit_margin: float | None = None
    da_pct_revenue: float | None = None
    capex_pct_revenue: float | None = None
    nwc_pct_revenue_change: float = 0.02


class MarketData(BaseModel):
    share_price: float = Field(..., description="Current market price in INR")
    shares_outstanding_cr: float = Field(..., description="Diluted shares in Crores")
    beta: float = 1.0
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    dividend_yield: float = 0.0
    risk_free_rate: float = 0.068       # ~10Y Indian G-Sec yield
    equity_risk_premium: float = 0.062  # India ERP
    cost_of_debt_pretax: float = 0.082  # INR corporate borrowing rate
    terminal_growth_rate: float = 0.045 # Nominal India long-term GDP growth proxy
    dcf_params: DCFParams = Field(default_factory=DCFParams)


class IndianCompanyInput(BaseModel):
    company_name: str
    symbol: str
    exchange: str = "NSE"
    sector: str
    industry: str = ""
    business_summary: str
    market_data: MarketData
    historical_financials: list[AnnualFinancials] = Field(..., min_length=2)