"""
WebSentry Backend Entrypoint
===============================
Run locally:  uvicorn app.main:app --reload --port 8000
Run via Docker: see docker-compose.yml / docs/DEPLOYMENT.md
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.audits import router as audits_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield  # nothing to clean up in the in-memory demo store


app = FastAPI(
    title="WebSentry API",
    description="Agentic website auditor: performance, security, SEO/accessibility, and link health.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to specific origins in production -- see docs/DEPLOYMENT.md
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(audits_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "websentry-backend"}


@app.get("/")
async def root():
    return {
        "service": "WebSentry API",
        "docs": "/docs",
        "health": "/health",
    }
