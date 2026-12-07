from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CompanyFinancials(BaseModel):
    """Financial metrics and KPIs for one company's fiscal year.

    Monetary amounts use individual units of the stated currency, such as
    dollars. KPI values are percentages, so 12.5 represents 12.5%.
    Missing or uncalculable values are represented by None.
    """

    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )

    company_name: str = Field(min_length=1)
    fiscal_year: int = Field(ge=1000, le=9999)
    currency: str = Field(pattern=r"^[A-Z]{3}$", examples=["USD"])

    revenue: Decimal | None = None
    net_income: Decimal | None = None
    operating_income: Decimal | None = None
    total_assets: Decimal | None = None
    total_liabilities: Decimal | None = None
    research_and_development_expenses: Decimal | None = None

    revenue_growth_pct: Decimal | None = None
    net_profit_margin_pct: Decimal | None = None
    operating_margin_pct: Decimal | None = None
    return_on_assets_pct: Decimal | None = None
    liabilities_to_assets_ratio_pct: Decimal | None = None
    research_and_development_intensity_pct: Decimal | None = None
