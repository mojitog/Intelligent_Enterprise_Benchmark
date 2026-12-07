import argparse
import json
import os
from pathlib import Path

from sqlalchemy import (
    Column, ForeignKeyConstraint, Integer, MetaData, Numeric, String, Table,
    create_engine,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from .models import CompanyFinancials


metadata = MetaData()

metrics = Table(
    "financial_metrics",
    metadata,
    Column("company_name", String, primary_key=True),
    Column("fiscal_year", Integer, primary_key=True),
    Column("currency", String(3), nullable=False),
    Column("revenue", Numeric),
    Column("net_income", Numeric),
    Column("operating_income", Numeric),
    Column("total_assets", Numeric),
    Column("total_liabilities", Numeric),
    Column("research_and_development_expenses", Numeric),
)

kpis = Table(
    "financial_kpis",
    metadata,
    Column("company_name", String, primary_key=True),
    Column("fiscal_year", Integer, primary_key=True),
    Column("revenue_growth_pct", Numeric),
    Column("net_profit_margin_pct", Numeric),
    Column("operating_margin_pct", Numeric),
    Column("return_on_assets_pct", Numeric),
    Column("liabilities_to_assets_ratio_pct", Numeric),
    Column("research_and_development_intensity_pct", Numeric),
    ForeignKeyConstraint(
        ["company_name", "fiscal_year"],
        ["financial_metrics.company_name", "financial_metrics.fiscal_year"],
    ),
)


def load_records(data_dir: Path) -> list[dict]:
    records = []
    seen = set()
    for path in sorted(data_dir.glob("*/FY*.json")):
        try:
            data = json.loads(path.read_bytes())
            record = CompanyFinancials.model_validate(data["financials"])
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Could not read financial data from {path}: {error}") from error

        key = (record.company_name, record.fiscal_year)
        if key in seen:
            raise ValueError(f"Duplicate company and year in {path}: {key}")
        seen.add(key)
        records.append(record.model_dump())
    return records


def upsert_rows(connection, table: Table, records: list[dict]) -> None:
    rows = [{column.name: record[column.name] for column in table.columns}
            for record in records]
    query = insert(table)
    # A rerun refreshes the values for the same company and year.
    query = query.on_conflict_do_update(
        index_elements=["company_name", "fiscal_year"],
        set_={
            column.name: query.excluded[column.name]
            for column in table.columns
            if not column.primary_key
        },
    )
    connection.execute(query, rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Load extracted financials into PostgreSQL.")
    parser.add_argument(
        "--data-dir", type=Path,
        default=Path("src/data/processed/extracted_metrics_and_KPIs"),
    )
    args = parser.parse_args()

    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        print("Set DATABASE_URL in .env and run with uv --env-file .env.")
        return 1

    try:
        url = make_url(database_url)
    except SQLAlchemyError:
        print("DATABASE_URL is invalid. Check the format in .env.example.")
        return 1
    if url.drivername not in {"postgresql", "postgresql+psycopg"}:
        print("DATABASE_URL must use postgresql+psycopg.")
        return 1

    try:
        records = load_records(args.data_dir)
    except ValueError as error:
        print(error)
        return 1
    if not records:
        print(f"No extracted financials found in {args.data_dir}. Run stage 03 first.")
        return 1

    engine = create_engine(url.set(drivername="postgresql+psycopg"))
    try:
        # Both tables are updated together, including on reruns.
        with engine.begin() as connection:
            metadata.create_all(connection)
            upsert_rows(connection, metrics, records)
            upsert_rows(connection, kpis, records)
    except SQLAlchemyError as error:
        print(f"PostgreSQL import failed ({type(error).__name__}). Check DATABASE_URL and database permissions.")
        return 1
    finally:
        engine.dispose()

    print(f"Stored {len(records)} company-years in financial_metrics and financial_kpis.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
