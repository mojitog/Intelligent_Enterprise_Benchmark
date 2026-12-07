import argparse
import os
from importlib import import_module
from pathlib import Path

from matplotlib.figure import Figure
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from ._files import write_atomic


storage = import_module(".04_store_financials", __package__)
METRICS = {
    "revenue": "Revenue",
    "net_income": "Net income",
    "operating_income": "Operating income",
    "total_assets": "Total assets",
    "total_liabilities": "Total liabilities",
    "research_and_development_expenses": "R&D expenses",
}
KPIS = {
    "revenue_growth_pct": "Revenue growth",
    "net_profit_margin_pct": "Net profit margin",
    "operating_margin_pct": "Operating margin",
    "return_on_assets_pct": "Return on assets",
    "liabilities_to_assets_ratio_pct": "Liabilities to assets",
    "research_and_development_intensity_pct": "R&D intensity",
}
BALANCE_FIELDS = {"total_assets", "total_liabilities"}
BILLION = 1_000_000_000
TARGET = "Microsoft"


def read_financials(database_url: str) -> list[dict]:
    url = make_url(database_url)
    if url.drivername not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must point to PostgreSQL.")
    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    metrics, kpis = storage.metrics, storage.kpis
    query = select(metrics, *(kpis.c[field] for field in KPIS)).outerjoin(kpis)
    try:
        with engine.connect() as connection:
            return [dict(row) for row in connection.execute(query).mappings()]
    finally:
        engine.dispose()


def aggregate(values: list, average: bool = False):
    # A missing input makes the total or average unavailable.
    if not values or any(value is None for value in values):
        return None
    total = sum(values)
    return total / len(values) if average else total


def group_periods(records: list[dict]) -> dict:
    years = sorted({row["fiscal_year"] for row in records})
    companies = sorted({row["company_name"] for row in records})
    by_key = {(row["company_name"], row["fiscal_year"]): row for row in records}
    periods = {}
    for year in years:
        periods[f"FY{year}"] = {
            company: by_key.get((company, year), {}) for company in companies
        }

    summary = {}
    for company in companies:
        company_rows = [by_key.get((company, year), {}) for year in years]
        summary[company] = {
            field: aggregate([row.get(field) for row in company_rows], average=field in KPIS)
            for field in [*METRICS, *KPIS]
        }
        # A balance sheet is a snapshot, so use the latest fiscal-year balance.
        for field in BALANCE_FIELDS:
            summary[company][field] = company_rows[-1].get(field)
    periods[f"FY{years[0]}–FY{years[-1]} summary"] = summary
    return periods


def comparison_table(company_rows: dict, fields: dict, *, percentages: bool) -> str:
    header = "| Company | " + " | ".join(fields.values()) + " |"
    separator = "| --- | " + " | ".join("---:" for _ in fields) + " |"
    lines = [header, separator]
    all_companies = list(company_rows.values())
    peers = [row for company, row in company_rows.items() if company != TARGET]
    comparison_rows = [
        *company_rows.items(),
        ("Peer average", {field: aggregate([row.get(field) for row in peers], True) for field in fields}),
        (
            "All-company average" if percentages else "All-company total",
            {field: aggregate([row.get(field) for row in all_companies], percentages) for field in fields},
        ),
    ]
    for company, row in comparison_rows:
        values = []
        for field in fields:
            value = row.get(field)
            if value is None:
                values.append("—")
            elif percentages:
                values.append(f"{value:,.2f}%")
            else:
                values.append(f"{value / BILLION:,.2f}")
        lines.append(f"| {company} | " + " | ".join(values) + " |")
    return "\n".join(lines)


def save_charts(periods: dict, fields: dict, path: Path, *, percentages: bool) -> None:
    figure = Figure(figsize=(13, 9), layout="constrained")
    figure.suptitle("KPI comparison" if percentages else "Financial metric comparison", fontsize=17)
    companies = list(next(iter(periods.values())))
    width = 0.8 / len(companies)
    for axis, (field, label) in zip(figure.subplots(3, 2).flat, fields.items()):
        axis.set_axisbelow(True)
        axis.grid(axis="y", alpha=0.25)
        axis.set_title(label)
        axis.set_ylabel("%" if percentages else "USD billions")
        for company_index, company in enumerate(companies):
            positions = []
            heights = []
            for period_index, rows in enumerate(periods.values()):
                value = rows[company].get(field)
                if value is not None:
                    positions.append(period_index + (company_index - (len(companies) - 1) / 2) * width)
                    heights.append(float(value if percentages else value / BILLION))
            axis.bar(positions, heights, width=width, label=company)
        axis.set_xticks(
            list(range(len(periods))),
            [label.replace(" summary", "\nsummary") for label in periods],
        )
    figure.axes[0].legend(loc="best", fontsize=8)
    figure.savefig(path, dpi=160)


def write_report(records: list[dict], output_dir: Path) -> Path:
    if not records:
        raise ValueError("No financial metrics found. Run stage 04 first.")
    if {row["currency"] for row in records} != {"USD"}:
        raise ValueError("This benchmark compares USD records. Normalize other currencies first.")

    periods = group_periods(records)
    output_dir.mkdir(parents=True, exist_ok=True)
    save_charts(periods, METRICS, output_dir / "financial_metrics.png", percentages=False)
    save_charts(periods, KPIS, output_dir / "financial_kpis.png", percentages=True)
    lines = [
        "# Quantitative benchmark",
        "",
        "Source: PostgreSQL tables `financial_metrics` and `financial_kpis`.",
        "Companies use their reported fiscal years, which can close on different dates.",
        "Peer averages exclude Microsoft and give each peer equal weight.",
        "The period summary sums revenue, income, and R&D across fiscal years,",
        "uses the latest fiscal-year assets and liabilities, and shows the simple",
        "average of the annual KPIs. Missing inputs appear as dashes.",
        "",
        "![Financial metric comparison](financial_metrics.png)",
        "",
        "![KPI comparison](financial_kpis.png)",
    ]
    for period, rows in periods.items():
        lines.extend([
            "", f"## {period}", "", "### Financial metrics (USD billions)", "",
            comparison_table(rows, METRICS, percentages=False),
            "", "### KPIs", "", comparison_table(rows, KPIS, percentages=True),
        ])
    report_path = output_dir / "quantitative_benchmark.md"
    write_atomic(report_path, "\n".join(lines) + "\n")
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a financial benchmark from PostgreSQL.")
    parser.add_argument(
        "--output-dir", type=Path,
        default=Path("src/data/processed/quantitative_benchmark"),
    )
    args = parser.parse_args()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        parser.error("Set DATABASE_URL in .env and run with uv --env-file .env.")
    try:
        records = read_financials(database_url)
        path = write_report(records, args.output_dir)
    except SQLAlchemyError as error:
        print(f"PostgreSQL read failed ({type(error).__name__}). Check DATABASE_URL and table access.")
        return 1
    except (OSError, ValueError) as error:
        print(f"Could not generate the benchmark: {error}")
        return 1
    print(f"Saved {path} from {len(records)} company-year records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
