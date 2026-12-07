import argparse
import json
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile


LOGGER = logging.getLogger(__name__)


def write_atomic(path: Path, content: str) -> None:
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        temporary_path = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


def make_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    return DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=PdfPipelineOptions(do_ocr=False, do_table_structure=True)
            )
        },
    )


def export_pdf(converter, pdf: Path, json_path: Path, markdown_path: Path) -> None:
    from docling.datamodel.base_models import ConversionStatus
    from pypdf import PdfReader

    result = converter.convert(pdf)
    if result.status != ConversionStatus.SUCCESS:
        raise RuntimeError(f"Docling conversion returned {result.status}: {result.errors}")

    with pdf.open("rb") as stream:
        reader = PdfReader(stream)
        metadata = {
            "company": pdf.parent.name,
            "filename": pdf.name,
            "page_count": len(reader.pages),
            "pdf_properties": {
                str(key): str(value) for key, value in (reader.metadata or {}).items()
            },
        }

    payload = {"metadata": metadata, "document": result.document.export_to_dict()}
    write_atomic(markdown_path, result.document.export_to_markdown())
    write_atomic(json_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract 10-K PDFs with Docling.")
    parser.add_argument("--raw-dir", type=Path, default=Path("src/data/raw"))
    parser.add_argument("--processed-dir", type=Path, default=Path("src/data/processed"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    sources = sorted(path for path in args.raw_dir.glob("*/*.pdf") if path.is_file())
    if not sources:
        LOGGER.error("No company PDFs found under %s", args.raw_dir)
        return 1

    converter = None
    failures = 0
    for pdf in sources:
        output_dir = args.processed_dir / pdf.parent.name
        json_path = output_dir / pdf.with_suffix(".json").name
        markdown_path = output_dir / pdf.with_suffix(".md").name
        try:
            if json_path.is_file():
                if not markdown_path.is_file():
                    from docling_core.types.doc import DoclingDocument

                    payload = json.loads(json_path.read_text(encoding="utf-8"))
                    document = DoclingDocument.model_validate(payload["document"])
                    write_atomic(markdown_path, document.export_to_markdown())
                LOGGER.info("Cached %s", pdf)
                continue

            LOGGER.info("Converting %s", pdf)
            output_dir.mkdir(parents=True, exist_ok=True)
            if converter is None:
                converter = make_converter()
            export_pdf(converter, pdf, json_path, markdown_path)
        except Exception:
            failures += 1
            LOGGER.exception("Failed to process %s", pdf)

    return int(failures > 0)
