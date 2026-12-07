import argparse
import hashlib
import json
import re
from importlib import import_module
from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
from docling_core.types.doc import DoclingDocument

from ._files import write_atomic


COLLECTION_NAME = "filing_markdown_minilm_v1"
CHUNK_WORDS = 100
OVERLAP_WORDS = 20
PAGE_MARKER = re.compile(r"(?m)^<!-- PDF page (\d+) -->[ \t]*$")
CRITERIA = {
    "ai-adoption": "Artificial intelligence adoption, generative AI products, AI infrastructure, and strategic AI investments",
    "process-automation": "Internal workflow automation, automated processes, employee productivity, and operational efficiency",
    "digital-transformation": "Cloud adoption, infrastructure modernization, enterprise digitalization, and technology partnerships",
}


def page_markdown(path: Path, document: dict, source_hash: str) -> str:
    header = f"<!-- Docling source {source_hash} -->\n"
    if path.is_file():
        markdown = path.read_text(encoding="utf-8")
        if markdown.startswith(header):
            return markdown

    doc = DoclingDocument.model_validate(document)
    pages = [header.rstrip()]
    for page in sorted(doc.pages):
        pages.append(f"<!-- PDF page {page} -->\n\n{doc.export_to_markdown(page_no=page)}")
    markdown = "\n\n".join(pages) + "\n"
    write_atomic(path, markdown)
    return markdown


def filing_chunks(markdown: str):
    pages = PAGE_MARKER.split(markdown)
    for page, body in zip(pages[1::2], pages[2::2]):
        # Index narrative Markdown for the qualitative criteria.
        narrative = "\n".join(
            line for line in body.splitlines() if not line.lstrip().startswith(("|", "<!--"))
        )
        words = list(re.finditer(r"\S+", narrative))

        start = 0
        while start < len(words):
            end = min(start + CHUNK_WORDS, len(words))
            yield int(page), narrative[words[start].start():words[end - 1].end()]
            if end == len(words):
                break
            start = end - OVERLAP_WORDS


def index_filings(collection, processed_dir: Path, raw_dir: Path) -> None:
    sources = sorted(
        path for path in processed_dir.glob("*/*.json")
        if path.is_file() and (raw_dir / path.parent.name / path.with_suffix(".pdf").name).is_file()
    )
    if not sources:
        raise ValueError(f"No Docling JSON files with matching PDFs in {processed_dir}. Run stage 01 first.")

    # Numbered Python modules are imported by name at runtime.
    fiscal_year = import_module(".02_filter_tables", __package__).filing_fiscal_year
    version = Path(__file__).read_bytes()
    for source in sources:
        source_data = source.read_bytes()
        company = source.parent.name
        pdf = raw_dir / company / source.with_suffix(".pdf").name
        markdown_path = source.with_suffix(".markdown")
        payload = json.loads(source_data)
        document = payload["document"]
        source_hash = hashlib.sha256(source_data).hexdigest()
        markdown = page_markdown(markdown_path, document, source_hash)
        fingerprint = hashlib.sha256(
            markdown.encode() + version + pdf.as_posix().encode()
        ).hexdigest()
        source_key = f"{company}/{markdown_path.name}"
        old = collection.get(where={"source_key": source_key}, include=["metadatas"])
        old_metadata = old["metadatas"]
        if old_metadata and all(
            item["fingerprint"] == fingerprint and item["chunk_count"] == len(old_metadata)
            for item in old_metadata
        ):
            print(f"Cached {source_key}")
            continue

        year = fiscal_year(document)
        chunks = list(filing_chunks(markdown))
        if not chunks:
            raise ValueError(f"No page-cited text found in {source}")

        common = {
            "company": company,
            "fiscal_year": year,
            "source_pdf": pdf.as_posix(),
            "source_markdown": markdown_path.as_posix(),
            "source_key": source_key,
            "fingerprint": fingerprint,
            "chunk_count": len(chunks),
        }
        ids = [f"{source_key}:{fingerprint}:{i}" for i in range(len(chunks))]
        # Stable IDs let an interrupted run retry the same batches safely.
        for start in range(0, len(chunks), 64):
            batch = chunks[start:start + 64]
            collection.upsert(
                ids=ids[start:start + len(batch)],
                documents=[text for _, text in batch],
                metadatas=[common | {"page": page} for page, _ in batch],
            )
        stale_ids = [
            item_id for item_id, item in zip(old["ids"], old_metadata)
            if item["fingerprint"] != fingerprint
        ]
        if stale_ids:
            collection.delete(ids=stale_ids)
        print(f"Indexed {source_key} ({year}): {len(chunks)} chunks")


def retrieve(collection, query: str, company: str | None, year: int | None, limit: int) -> list[dict]:
    filters = []
    if company:
        filters.append({"company": company.casefold()})
    if year is not None:
        filters.append({"fiscal_year": year})
    where = None
    if len(filters) == 1:
        where = filters[0]
    elif filters:
        where = {"$and": filters}

    # Fetch extra results so overlapping chunks from one page do not crowd out sources.
    results = collection.query(
        query_texts=[query],
        n_results=min(limit * 4, collection.count()),
        where=where,
    )
    evidence = []
    cited_pages = set()
    for text, info, distance in zip(
        results["documents"][0], results["metadatas"][0], results["distances"][0]
    ):
        page_key = (info["source_pdf"], info["page"])
        if page_key in cited_pages:
            continue
        cited_pages.add(page_key)
        evidence.append({
            "company": info["company"],
            "fiscal_year": info["fiscal_year"],
            "source_pdf": info["source_pdf"],
            "source_markdown": info["source_markdown"],
            "page": info["page"],
            "citation": f"{info['company']} FY{info['fiscal_year']} 10-K, PDF p. {info['page']}",
            "distance": distance,
            "text": text,
        })
        if len(evidence) == limit:
            break
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description="Index filings and retrieve page-cited evidence.")
    parser.add_argument("--db-dir", type=Path, default=Path("src/data/processed/chroma"))
    commands = parser.add_subparsers(dest="command", required=True)
    index = commands.add_parser("index")
    index.add_argument("--processed-dir", type=Path, default=Path("src/data/processed"))
    index.add_argument("--raw-dir", type=Path, default=Path("src/data/raw"))
    search = commands.add_parser("search")
    query = search.add_mutually_exclusive_group(required=True)
    query.add_argument("--query")
    query.add_argument("--criterion", choices=CRITERIA)
    search.add_argument("--company")
    search.add_argument("--year", type=int)
    search.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    if args.command == "search" and args.limit < 1:
        parser.error("--limit must be at least 1")

    # Keep model weights next to the local index so later searches work offline.
    embedding = ONNXMiniLM_L6_V2()
    embedding.DOWNLOAD_PATH = args.db_dir / "models" / embedding.MODEL_NAME
    client = chromadb.PersistentClient(path=str(args.db_dir))
    collection = client.get_or_create_collection(
        COLLECTION_NAME,
        embedding_function=embedding,
        configuration={"hnsw": {"space": "cosine"}},
    )
    if args.command == "index":
        index_filings(collection, args.processed_dir, args.raw_dir)
        print(f"Total indexed chunks: {collection.count()}")
    else:
        if collection.count() == 0:
            parser.error("The index is empty. Run the index command first.")
        prompt = args.query if args.query is not None else CRITERIA[args.criterion]
        if not prompt.strip():
            parser.error("--query cannot be empty")
        evidence = retrieve(collection, prompt, args.company, args.year, args.limit)
        print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
