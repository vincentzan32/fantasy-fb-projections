"""Vercel entry point: the API as a serverless function, under /api on the site's domain.

vercel.json sends every /api/* request here; the frontend's static files are served by
Vercel directly. The function sees the full path (/api/meta), so the API is mounted at /api.
"""

import sys
from pathlib import Path

# The package lives in src/ (the repo's layout); make it importable without installing it.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi import FastAPI  # noqa: E402

from ffproj.api.main import app as api  # noqa: E402

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/api", api)
