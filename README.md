# Phase 1: 

# Agentic AI Financial and Strategic Benchmarking System

## Business Objective

Develop an AI-powered document intelligence and benchmarking system that evaluates a company's financial performance, operational efficiency, and technology strategy against industry competitors.

The system combines structured financial data extraction, quantitative analysis, retrieval-augmented generation (RAG), and agentic AI to identify performance gaps, competitive advantages, risks, and strategic improvement opportunities.

## Dataset

- **Target company:** Microsoft
- **Competitors:** Oracle, NVIDIA
- **Reporting periods:** FY2025 and FY2026
- **Document format:** PDF
- **Data sources:** Public annual reports and SEC filings
- **Accounting standard:** US GAAP
- **Currency:** USD

Public documents from Microsoft are used to simulate internal company documents.

## PDF ingestion

Run `uv run python -m intelligent_enterprise_benchmark.01_ingest` from the
repository root. The `uv run intelligent-enterprise-benchmark` command also
runs this step.
Docling extracts text and tables from each PDF in `src/data/raw/<company>/`
and writes matching `.json` and `.md` files to `src/data/processed/<company>/`.
JSON also includes PDF properties, page count, and Docling page provenance.
The first conversion may download Docling's models. OCR is disabled for these
text-based filings.

An existing JSON file skips PDF conversion. If Markdown is missing, it is
regenerated from the cached JSON. Delete a PDF's processed JSON to reparse
that PDF after replacing it.

Run `uv run python -m intelligent_enterprise_benchmark.02_filter_tables` to
select candidate financial tables from the Docling JSON. The filter writes
`src/data/processed/tables/<company>/FY<year>.json` using the fiscal year
stated on the filing cover. Each export includes the original table rows,
page references, matched labels, and inputs that may support KPI calculations.
The filter reuses an export when the source JSON and filter code are unchanged.
An empty export means that no table in the source matched the filter.

## Financial extraction

Fill in `OPENROUTER_API_KEY` in the local, Git-ignored `.env` file. If the file
is missing, copy `.env.example` to `.env` first. The default model is
`nvidia/nemotron-3-ultra-550b-a55b:free`, called through LangChain's
`ChatOpenRouter` integration.

Try a single company-year before running the full batch.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.03_extract_financials --company oracle --year 2026
```

Omit the two filters to process all company-years. Validated results and source
references are written to
`src/data/processed/extracted_metrics_and_KPIs/<company>/FY<year>.json`.
Python calculates the KPIs from the extracted figures. Missing figures remain
null, and successful results are reused while the inputs and model stay the same.

## PostgreSQL storage

Set `DATABASE_URL` in `.env` to an existing PostgreSQL database using the
format in `.env.example`. The loader creates two tables in that database.
`financial_metrics` stores the currency and six raw metrics.
`financial_kpis` stores the six percentages. Both use company name and fiscal
year as their key, so rerunning the loader updates the same rows.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.04_store_financials
```

### Quantitative benchmark report

Read the PostgreSQL tables and generate company comparisons, peer averages,
and charts for each fiscal year and the full period.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.07_quantitative_benchmark
```

The report and its two PNG charts are saved in
`src/data/processed/quantitative_benchmark/`.

## Quantitative Benchmarking

### Raw Financial Metrics

| Metric | Description |
|---|---|
| Revenue | Total income generated from business activities before expenses |
| Net Income | Profit remaining after all expenses and taxes |
| Operating Income | Profit generated from core business operations |
| Total Assets | Total economic resources owned or controlled by the company |
| Total Liabilities | Total financial obligations of the company |
| R&D Expenses | Reported expenditure on research and development |

### Calculated KPIs

| KPI | Formula | Objective |
|---|---|---|
| Revenue Growth | (Current Revenue − Previous Revenue) / Previous Revenue × 100 | Evaluate business growth |
| Net Profit Margin | Net Income / Revenue × 100 | Evaluate overall profitability |
| Operating Margin | Operating Income / Revenue × 100 | Evaluate operational profitability |
| Return on Assets (ROA) | Net Income / Average Total Assets × 100 | Evaluate asset utilization |
| Liabilities-to-Assets Ratio | Total Liabilities / Total Assets × 100 | Evaluate financial leverage |
| R&D Intensity | R&D Expenses / Revenue × 100 | Evaluate relative investment in research and innovation |

## Qualitative Benchmarking

| Criterion | Evaluation Scope |
|---|---|
| AI Adoption | AI-powered products, generative AI initiatives, AI infrastructure and strategic investments |
| Process Automation | Internal workflow automation, intelligent automation, productivity improvements and operational efficiency initiatives |
| Digital Transformation | Cloud adoption, infrastructure modernization, enterprise digitalization and technology partnerships |

### Retrieve evidence from the filings

Build the local Chroma index from page-marked `.markdown` exports. Stage 05
creates these exports from Docling's layout and page information, then
embeds Markdown narrative excerpts. The first run downloads the MiniLM
embedding model. Unchanged Markdown files reuse their indexed chunks.

```powershell
uv run python -m intelligent_enterprise_benchmark.05_retrieve_evidence index
```

Search a criterion or pass your own text with `--query`.

```powershell
uv run python -m intelligent_enterprise_benchmark.05_retrieve_evidence search --criterion ai-adoption --company microsoft --year 2026 --limit 5
```

The results include excerpts, the original PDF path, and one-based PDF page
numbers. Search each company and year separately when collecting evidence for
a comparison. Chroma keeps the index and model under `src/data/processed/chroma`.

### Analyze qualitative evidence

Stage 06 retrieves five excerpts for each criterion and sends the three
groups to the configured OpenRouter model. It asks for findings based only
on the excerpts supplied for each criterion and validates the model's
citation IDs. It saves the findings and PDF page references to
`src/data/processed/qualitative_benchmark/<company>/FY<year>.json`. A single
`qualitative_findings.md` in the same output directory lists each answer
with links to its cited PDF pages.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.06_qualitative_benchmark
```

Use `--company` or `--year` to run a subset. Cached findings are reused when
the evidence and model are unchanged.

## Benchmarking Methodology

- Extract and validate structured financial metrics from annual reports.
- Normalize financial values, units and reporting periods.
- Calculate financial KPIs using deterministic Python functions.
- Compare the target company against individual competitors and the peer-group average.
- Retrieve relevant textual evidence using RAG.
- Perform qualitative analysis through agentic AI.
- Identify financial and strategic performance gaps.
- Generate an evidence-based benchmarking report with source citations.

## Generate both reports with one API call

Start the local server from the project root in PowerShell.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.api
```

Open [FastAPI Swagger UI](http://127.0.0.1:8000/docs), expand `POST /reports`,
select **Try it out**, then **Execute**. You can also use PowerShell in a second terminal.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/reports -ContentType application/json -Body '{}'
```

Each request runs stages 06 and 07 using the existing stage 05 Chroma index
and PostgreSQL data. Refresh these inputs first when adding filings. Set
`DATABASE_URL` and `OPENROUTER_API_KEY` in `.env`. Stage 06 reuses matching
cached findings and may incur OpenRouter charges for new or changed inputs.
Stage 07 also regenerates both charts.

Stage 08 exports each successful report to the project root under
`results/qualitative_findings.pdf` and `results/quantitative_benchmark.pdf`.
The response includes the Markdown `path` and `pdf` path for each report.
To rebuild only the PDFs from existing Markdown and charts, run
`uv run python -m intelligent_enterprise_benchmark.08_generate_pdf`.

HTTP 500 indicates at least one failure. Check the JSON response for each
stage and the server terminal for details. Concurrent requests return HTTP 409.

## Expected Output

An automatically generated benchmarking report containing:

- Executive summary
- Financial performance comparison
- Historical growth analysis
- KPI tables and visualizations
- Technology strategy comparison
- Competitive strengths and weaknesses
- Strategic improvement recommendations
- Document references and source citations

## Data Quality and Constraints

- Missing values must not be fabricated.
- Financial calculations must be reproducible.
- Generated claims must be supported by document evidence.
- Differences in fiscal years, business models and accounting definitions must be considered.
- Qualitative findings represent publicly disclosed initiatives rather than independently verified organizational capabilities.
