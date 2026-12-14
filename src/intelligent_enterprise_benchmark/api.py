"""Local HTTP entry point for the two benchmark generators."""

import logging
import subprocess
import sys
from importlib import import_module
from pathlib import Path
from threading import Lock

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

export_pdf = import_module(".08_generate_pdf", __package__).export_pdf
app = FastAPI(title="Intelligent Enterprise Benchmark")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

REPORTS = {
    "qualitative": ("06_qualitative_benchmark", "qualitative_benchmark/qualitative_findings.md"),
    "quantitative": ("07_quantitative_benchmark", "quantitative_benchmark/quantitative_benchmark.md"),
}
generation_lock = Lock()


def generate_reports() -> dict:
    results = {}
    for name, (module, filename) in REPORTS.items():
        path = Path("src/data/processed") / filename
        try:
            process = subprocess.run(
                [sys.executable, "-m", f"intelligent_enterprise_benchmark.{module}"],
                timeout=3600,
            )
            if process.returncode or not path.is_file():
                results[name] = {"error": "Generation failed. Check the server console."}
            else:
                results[name] = {"path": path.as_posix()}
                try:
                    results[name]["pdf"] = export_pdf(path).as_posix()
                except Exception:
                    logging.exception("PDF export failed for %s", path)
                    results[name]["error"] = "PDF export failed. Check the server console."
        except subprocess.TimeoutExpired:
            results[name] = {"error": "Generation exceeded one hour."}
        except OSError:
            results[name] = {"error": "Could not start the generator."}
    return results


@app.post(
    "/reports",
    responses={
        403: {"description": "External origin"},
        409: {"description": "Generation already running"},
        500: {"description": "One or more generators failed"},
    },
)
def create_reports(request: Request):
    """Generate both local benchmark reports and return their file paths."""
    # Allow Swagger UI on this server while blocking third-party browser requests.
    origin = request.headers.get("origin")
    if origin is not None and origin != str(request.base_url).rstrip("/"):
        return JSONResponse({"error": "External origin blocked."}, status_code=403)
    if not generation_lock.acquire(blocking=False):
        return JSONResponse({"error": "Report generation already running."}, status_code=409)
    try:
        results = generate_reports()
    finally:
        generation_lock.release()
    failed = any("error" in result for result in results.values())
    return JSONResponse(results, status_code=500 if failed else 200)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
