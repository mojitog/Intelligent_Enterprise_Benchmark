# Intelligent Enterprise Benchmark

Compare Microsoft with NVIDIA and Oracle using six annual Form 10-K filings from FY2025 and FY2026. The project produces two reports from the same filings. One compares financial performance. The other links findings about technology adoption to specific pages in the source PDFs.

## Results

Open either report directly from the repository. No installation or API key is needed to read the PDFs.

| Report | What it contains |
| --- | --- |
| [Quantitative benchmark](results/quantitative_benchmark.pdf) | Annual comparisons, a two-year summary, peer averages, six financial metrics, six KPIs and two charts |
| [Qualitative findings](results/qualitative_findings.pdf) | One section per company and fiscal year covering AI adoption, process automation and digital transformation |

Keep the `results/` and `src/data/raw/` directories in their original relative locations for local citation links to work. If your PDF viewer blocks local links, use the company, fiscal year and PDF page printed beside each citation.

## How it works

The pipeline converts each filing once, then processes financial tables and narrative disclosures separately. Both paths feed the PDF exporter.

```text
10-K PDFs → 01 Ingest
              ├─ 02 Filter tables → 03 Extract metrics and calculate KPIs
              │                       └─ 04 Store in PostgreSQL → 07 Quantitative report ─┐
              └─ 05 Index evidence in Chroma → 06 Qualitative report ────────────────────┤
                                                                                         └─ 08 Export PDFs
```

| Technology | Role |
| --- | --- |
| Python 3.13 and uv | Run the pipeline and install the dependencies recorded in `uv.lock`. |
| Docling and pypdf | Extract document structure, text, tables, page counts and PDF metadata. |
| LangChain, OpenRouter and Pydantic | Send selected tables or excerpts to a language model and validate structured responses. Python calculates the KPIs. |
| ChromaDB and ONNX MiniLM-L6-v2 | Index passages locally and retrieve relevant evidence by company, fiscal year and criterion. |
| PostgreSQL, SQLAlchemy and Psycopg | Store and query financial metrics and KPIs by company and fiscal year. |
| Matplotlib and ReportLab | Draw comparison charts and turn the Markdown reports into PDFs. |
| FastAPI and Uvicorn | Expose local report generation through HTTP and Swagger UI. |

## Run from a fresh checkout

Run the following PowerShell commands from the repository root. The six source PDFs are included. The processed data, Chroma index and PostgreSQL records must be built locally.

### 1. Install and configure

Install [uv](https://docs.astral.sh/uv/) and have a running PostgreSQL server available. Create an empty database or choose an existing one where your user can create tables, read and write records.

```powershell
uv sync --locked
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` with your own values. Keep credentials out of version control.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection for stages 04 and 07, for example `postgresql+psycopg://user:password@localhost:5432/benchmark`. |
| `OPENROUTER_API_KEY` | Required for uncached model requests in stages 03 and 06. |
| `OPENROUTER_MODEL` | Optional OpenRouter model ID. Leave blank to use the default configured in the scripts. |

The first run may download document processing and embedding models. Stages 03 and 06 send selected filing content to OpenRouter and may incur charges. Review the model and data permissions before processing additional documents.

### 2. Prepare the data

Run each command in order. Resolve any errors before continuing.

```powershell
uv run python -m intelligent_enterprise_benchmark.01_ingest
uv run python -m intelligent_enterprise_benchmark.02_filter_tables
uv run --env-file .env python -m intelligent_enterprise_benchmark.03_extract_financials
uv run --env-file .env python -m intelligent_enterprise_benchmark.04_store_financials
uv run python -m intelligent_enterprise_benchmark.05_retrieve_evidence index
```

Stage 04 creates the `financial_metrics` and `financial_kpis` tables and updates existing rows for the same company and year. Stage 05 creates the local index under `src/data/processed/chroma/`.

### 3. Generate both reports

Start the local API and leave the terminal open.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.api
```

Open [Swagger UI](http://127.0.0.1:8000/docs), expand **POST /reports**, select **Try it out**, then **Execute**. Alternatively, run this request in a second PowerShell terminal.

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/reports -ContentType application/json -Body '{}'
```

**Each request runs stages 06–08.** It uses the existing index and database, reuses matching cached findings, refreshes the charts and exports each successful report. Adding a filing requires running the preparation steps again.

## API reference

The server listens on `127.0.0.1:8000`. It is intended for local use. Stop it with **Ctrl+C**.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/reports` | Generate both reports. No request fields are required. The request waits for completion. |
| GET | [`/docs`](http://127.0.0.1:8000/docs) | Explore and execute the endpoint in Swagger UI. |
| GET | [`/openapi.json`](http://127.0.0.1:8000/openapi.json) | Read the machine-readable API schema. |

A successful request returns HTTP 200 with local paths relative to the project root.

```json
{
  "qualitative": {
    "path": "src/data/processed/qualitative_benchmark/qualitative_findings.md",
    "pdf": "results/qualitative_findings.pdf"
  },
  "quantitative": {
    "path": "src/data/processed/quantitative_benchmark/quantitative_benchmark.md",
    "pdf": "results/quantitative_benchmark.pdf"
  }
}
```

| HTTP status | What to do |
| --- | --- |
| 403 | Use the server's own Swagger UI or a local client. The API rejects cross-origin browser requests. |
| 409 | Wait for the active generation request to finish. |
| 500 | Check each report's `error` field and the server terminal. One report can succeed independently. A previous PDF may still be on disk if the latest export failed. |

## Run without the API

After preparing the data, run these commands to generate the Markdown reports, charts and PDFs directly.

```powershell
uv run --env-file .env python -m intelligent_enterprise_benchmark.06_qualitative_benchmark
uv run --env-file .env python -m intelligent_enterprise_benchmark.07_quantitative_benchmark
uv run python -m intelligent_enterprise_benchmark.08_generate_pdf
```

**PDF-only refresh.** Run just the last command when both Markdown files and the two chart PNGs already exist. This step works offline without PostgreSQL or OpenRouter.

**Inspect evidence.** After indexing, use the search command to review the passages behind a criterion.

```powershell
uv run python -m intelligent_enterprise_benchmark.05_retrieve_evidence search --company oracle --year 2025 --criterion ai-adoption
```

For a focused rerun, stages 03 and 06 also accept `--company oracle --year 2025`. Stage 06 rebuilds the combined report from all saved company-year findings.

## Reading the results

### Financial comparisons

- The report shows revenue, net income, operating income, total assets, total liabilities and R&D expenses in USD billions. A dash indicates missing data.
- The six percentage KPIs are revenue growth, net profit margin, operating margin, return on assets, liabilities to assets and R&D intensity. Return on assets uses the average of current and previous fiscal year-end assets.
- The peer average gives NVIDIA and Oracle equal weight and excludes Microsoft. The all-company rows include Microsoft.
- The period summary sums revenue, income and R&D, uses the latest assets and liabilities, and averages annual KPIs. Fiscal year-end dates can differ across companies.

### Qualitative evidence

**Supported** findings include an explanation and page citations. **Insufficient evidence** appears alone when the retrieved passages do not support a conclusion. This status leaves the company's actual practice undetermined. Review the cited filing pages before relying on model-generated interpretations.

## Core project structure

```text
.
├── results/                         Final PDF reports
├── src/
│   ├── data/
│   │   ├── raw/                     <company>/10-K-<year>.pdf
│   │   └── processed/               Generated locally, ignored by Git
│   │       ├── tables/
│   │       ├── extracted_metrics_and_KPIs/
│   │       ├── chroma/
│   │       ├── qualitative_benchmark/
│   │       └── quantitative_benchmark/
│   └── intelligent_enterprise_benchmark/
│       ├── 01_ingest.py
│       ├── 02_filter_tables.py
│       ├── 03_extract_financials.py
│       ├── 04_store_financials.py
│       ├── 05_retrieve_evidence.py
│       ├── 06_qualitative_benchmark.py
│       ├── 07_quantitative_benchmark.py
│       ├── 08_generate_pdf.py
│       ├── api.py                   FastAPI application
│       ├── models.py                Data validation
│       └── _files.py                Atomic file writes
├── .env.example
├── .python-version
├── pyproject.toml
└── uv.lock
```

## Updating filings

Use text-based PDFs named like `src/data/raw/oracle/10-K-2025.pdf`. OCR is disabled. Stage 01 reuses an existing JSON export by filename. If you replace a PDF under the same name, move its matching `src/data/processed/<company>/10-K-<year>.json` outside the processed directory before rerunning stages 01–05. Then request fresh reports.
