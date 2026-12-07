import argparse
import hashlib
import json
import logging
import re
from collections import defaultdict
from pathlib import Path

from ._files import write_atomic


LOGGER = logging.getLogger(__name__)

KEYWORDS = {
    "revenue": ("revenue", "revenues", "total revenue", "total revenues", "net revenue",
                "net revenues", "net sales", "total net sales", "sales"),
    "net_income": ("net income", "net income (loss)", "net loss", "net earnings", "net profit"),
    "operating_income": ("operating income", "operating income (loss)", "operating loss",
                         "operating profit", "income from operations", "loss from operations"),
    "total_assets": ("total assets", "assets total"),
    "total_liabilities": ("total liabilities", "liabilities total"),
    "research_and_development_expenses": (
        "research and development", "research & development", "research and development expenses",
        "research and development costs", "R&D", "R&D expenses", "R&D costs",
        "research, development and engineering",
    ),
    "revenue_growth_pct": ("revenue growth", "total revenue growth", "growth in revenue",
                           "sales growth", "year-over-year revenue growth", "revenue growth rate"),
    "net_profit_margin_pct": ("net profit margin", "net margin", "net income margin"),
    "operating_margin_pct": ("operating margin", "operating profit margin", "operating income margin"),
    "return_on_assets_pct": ("return on assets", "return on average assets", "ROA"),
    "liabilities_to_assets_ratio_pct": ("liabilities to assets", "liabilities to assets ratio",
                                       "total liabilities to total assets"),
    "research_and_development_intensity_pct": (
        "research and development intensity", "R&D intensity", "R&D as a percentage of revenue",
        "research and development as a percentage of revenue", "R&D as a percent of revenue",
    ),
}

KPI_INPUTS = {
    "revenue_growth_pct": ("revenue",),
    "net_profit_margin_pct": ("net_income", "revenue"),
    "operating_margin_pct": ("operating_income", "revenue"),
    "return_on_assets_pct": ("net_income", "total_assets"),
    "liabilities_to_assets_ratio_pct": ("total_liabilities", "total_assets"),
    "research_and_development_intensity_pct": ("research_and_development_expenses", "revenue"),
}

LIABILITY_SUBTOTALS = {
    "total current liabilities", "total non current liabilities",
    "total noncurrent liabilities", "total long term liabilities",
}
FISCAL_YEAR = re.compile(
    r"\bfor\s+the\s+(?:fiscal\s+)?year\s+ended\s+[a-z]+\s+\d{1,2},?\s+(\d{4})\b",
    re.IGNORECASE,
)
NUMBER = re.compile(r"[($+\-−\s]*\d[\d,.]*(?:\s*[%)]?\s*)")
UNIT_LABEL = re.compile(r"^\(?\s*(?:dollars\s+)?in\s+(?:thousands|millions|billions)\b", re.I)


def normalize_label(text: str) -> str:
    # A row label may end with a footnote marker such as "(1)".
    text = re.sub(r"(?:\s*\[\d+\]|\s*\(\d+\)|\s*[*†‡]+)+\s*$", "", text)
    return " ".join(re.sub(r"[^\w]+", " ", text.casefold()).split())


LABEL_FIELDS = {
    normalize_label(label): field for field, labels in KEYWORDS.items() for label in labels
}


def filing_fiscal_year(document: dict) -> int:
    # The year on the filing cover is the reporting year.
    cover = " ".join(
        item["text"]
        for item in document["texts"]
        if any(location["page_no"] == 1 for location in item["prov"])
    )
    match = FISCAL_YEAR.search(cover)
    if match is None:
        raise ValueError("No fiscal year-end declaration found on the filing cover")
    return int(match.group(1))


def nearby_context(table: dict, context_by_page: dict) -> list[str]:
    above_table = []
    for location in table["prov"]:
        box = location["bbox"]
        for text, text_box in context_by_page[location["page_no"]]:
            if text_box["coord_origin"] != box["coord_origin"]:
                continue
            gap = text_box["b"] - box["t"]
            if box["coord_origin"] == "TOPLEFT":
                # Top-left coordinates increase down the page.
                gap = -gap
            if 0 <= gap <= 120:
                above_table.append((gap, text))
    closest = sorted(above_table)[:4]
    return list(dict.fromkeys(text for _, text in reversed(closest)))


def index_page_headings(text_items: list[dict]) -> dict:
    context_by_page = defaultdict(list)
    for item in text_items:
        if item["label"] in {"title", "section_header"} or UNIT_LABEL.match(item["text"]):
            for location in item["prov"]:
                context_by_page[location["page_no"]].append((item["text"], location["bbox"]))
    return context_by_page


def match_rows(rows: list[list[str]]) -> tuple[dict, list[dict]]:
    matches = {}
    liability_subtotals = []
    for row_index, row in enumerate(rows):
        # Skip headings and other rows with no numeric value.
        if not any(NUMBER.fullmatch(cell.strip()) for cell in row):
            continue
        for label in dict.fromkeys(row):
            normalized = normalize_label(label)
            field = LABEL_FIELDS.get(normalized)
            if field:
                matches.setdefault(field, []).append({"row": row_index, "label": label})
            elif normalized in LIABILITY_SUBTOTALS:
                liability_subtotals.append({"row": row_index, "label": label})
    return matches, liability_subtotals


def filter_document(document: dict) -> list[dict]:
    candidates = []
    texts = {item["self_ref"]: item["text"] for item in document["texts"]}
    context_by_page = index_page_headings(document["texts"])

    for table in document["tables"]:
        rows = [[cell["text"] for cell in row] for row in table["data"]["grid"]]
        matches, subtotals = match_rows(rows)
        if not matches and not subtotals:
            continue

        # These are clues for later calculations, such as revenue for margins.
        kpi_inputs = {}
        for kpi, fields in KPI_INPUTS.items():
            available = [field for field in fields if field in matches]
            if kpi == "liabilities_to_assets_ratio_pct" and subtotals:
                available.append("liability_subtotals")
            if available:
                kpi_inputs[kpi] = available

        candidates.append({
            "table_ref": table["self_ref"],
            "provenance": table["prov"],
            "nearby_headings_and_units": nearby_context(table, context_by_page),
            "captions": [
                texts[ref["$ref"]] for ref in table["captions"] if ref["$ref"] in texts
            ],
            "footnotes": [
                texts[ref["$ref"]] for ref in table["footnotes"] if ref["$ref"] in texts
            ],
            "keyword_matches": matches,
            "liability_subtotals": subtotals,
            "kpi_input_matches": kpi_inputs,
            "rows": rows,
        })
    return candidates


def process_filing(source: Path, output_dir: Path, filter_version: str) -> None:
    source_stat = source.stat()
    fingerprint = {
        "source_json": source.as_posix(),
        "size": source_stat.st_size,
        "mtime_ns": source_stat.st_mtime_ns,
        "filter_version": filter_version,
    }

    previous_path = None
    owners = {}
    for output in sorted(output_dir.glob("FY*.json")):
        try:
            cached = json.loads(output.read_text(encoding="utf-8"))
        except (UnicodeError, ValueError):
            continue
        cache = cached.get("cache", {})
        if cache == fingerprint:
            LOGGER.info("Cached %s", output)
            return
        owner = cache.get("source_json")
        owners[output] = owner
        if owner == fingerprint["source_json"]:
            previous_path = output

    payload = json.loads(source.read_text(encoding="utf-8"))
    document = payload["document"]
    fiscal_year = filing_fiscal_year(document)
    candidates = filter_document(document)
    output = output_dir / f"FY{fiscal_year}.json"
    owner = owners.get(output)
    if owner and owner != fingerprint["source_json"]:
        raise ValueError(f"{output} already contains tables from {owner}")

    result = {
        "company": source.parent.name,
        "fiscal_year": fiscal_year,
        "source_pdf": payload["metadata"]["filename"],
        "cache": fingerprint,
        "total_tables": len(document["tables"]),
        "matched_tables": len(candidates),
        "tables": candidates,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    write_atomic(output, json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if previous_path is not None and previous_path != output:
        previous_path.unlink()
    LOGGER.info("%s: selected %d of %d tables", output, len(candidates), result["total_tables"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Filter Docling tables for financial benchmarking.")
    parser.add_argument("--processed-dir", type=Path, default=Path("src/data/processed"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    sources = sorted(
        path for path in args.processed_dir.glob("*/*.json")
        if path.is_file() and path.parent.name != "tables"
    )
    if not sources:
        LOGGER.error("No company Docling JSON files found under %s", args.processed_dir)
        return 1

    filter_version = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    failures = 0
    for source in sources:
        try:
            process_filing(source, args.processed_dir / "tables" / source.parent.name, filter_version)
        except (OSError, ValueError, KeyError, TypeError):
            failures += 1
            LOGGER.exception("Failed to filter %s", source)
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
