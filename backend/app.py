from __future__ import annotations

import os
import base64
import json
import shutil
import tempfile
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles

from backend.normalizer import normalize_pdf

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
app = FastAPI(title="Span Space Normalizer", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")


@app.get("/", response_class=HTMLResponse)
def home():
    return (FRONTEND / "index.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Span Space Normalizer"}


@app.post("/api/normalize-span-spaces")
async def normalize_span_spaces(file: UploadFile = File(...)):
    filename = file.filename or "uploaded.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    # Limit upload size to 250 MB to protect local resources.
    max_bytes = 250 * 1024 * 1024
    temp_dir = Path(tempfile.mkdtemp(prefix="span_normalizer_"))
    input_path = temp_dir / "input.pdf"
    output_path = temp_dir / "normalized.pdf"

    try:
        total = 0
        with input_path.open("wb") as target:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(status_code=413, detail="PDF is larger than the 250 MB limit.")
                target.write(chunk)

        if total == 0:
            raise HTTPException(status_code=400, detail="The uploaded PDF is empty.")

        try:
            report = normalize_pdf(input_path, output_path)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"PDF processing failed: {exc}") from exc

        headers = {
            "X-Spans-Updated": str(report["updated"]),
            "X-Spans-Reencoded": str(report.get("reencoded", 0)),
            "X-Spans-Inspected": str(report["span_elements"]),
            "X-Span-Elements": str(report["span_elements"]),
            "X-Already-Compliant": str(report["already_compliant"]),
            "X-Empty-Spans": str(report["empty_actualtext"]),
            "X-Missing-ActualText": str(report["missing_actualtext"]),
            "X-Unreadable-ActualText": str(report["unreadable_actualtext"]),
            "X-Verification-Failures": str(report["verification_failures"]),
            "X-Span-Changes": base64.urlsafe_b64encode(
                json.dumps(report.get("changes", []), ensure_ascii=False).encode("utf-8")
            ).decode("ascii"),
            "Content-Disposition": f'attachment; filename="{Path(filename).stem}_normalized.pdf"',
        }
        return FileResponse(
            output_path,
            media_type="application/pdf",
            filename=f"{Path(filename).stem}_normalized.pdf",
            headers=headers,
            background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
        )
    except HTTPException:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    finally:
        await file.close()
