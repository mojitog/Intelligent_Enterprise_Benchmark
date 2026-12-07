# Phase 1: 

# Agentic AI Financial and Strategic Benchmarking System

## Business Objective

Develop an AI-powered document intelligence and benchmarking system that evaluates a company's financial performance, operational efficiency, and technology strategy against industry competitors.

The system combines structured financial data extraction, quantitative analysis, retrieval-augmented generation (RAG), and agentic AI to identify performance gaps, competitive advantages, risks, and strategic improvement opportunities.

## Dataset

- **Target company:** Microsoft
- **Competitors:** Oracle, IBM, NVIDIA
- **Reporting periods:** FY2025 and FY2026
- **Document format:** PDF
- **Data sources:** Public annual reports and SEC filings
- **Accounting standard:** US GAAP
- **Currency:** USD

Public documents from Microsoft are used to simulate internal company documents.

## PDF ingestion

Run `uv run intelligent-enterprise-benchmark` from the repository root.
Docling extracts text and tables from each PDF in `src/data/raw/<company>/`
and writes matching `.json` and `.md` files to `src/data/processed/<company>/`.
JSON also includes PDF properties, page count, and Docling page provenance.
The first conversion may download Docling's models. OCR is disabled for these
text-based filings.

An existing JSON file skips PDF conversion. If Markdown is missing, it is
regenerated from the cached JSON. Delete a PDF's processed JSON to reparse
that PDF after replacing it.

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

## Benchmarking Methodology

- Extract and validate structured financial metrics from annual reports.
- Normalize financial values, units and reporting periods.
- Calculate financial KPIs using deterministic Python functions.
- Compare the target company against individual competitors and the peer-group average.
- Retrieve relevant textual evidence using RAG.
- Perform qualitative analysis through agentic AI.
- Identify financial and strategic performance gaps.
- Generate an evidence-based benchmarking report with source citations.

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
