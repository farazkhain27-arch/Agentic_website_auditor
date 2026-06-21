"""
Audit API Routes
==================
POST   /api/audits            - start a new audit (returns audit_id immediately)
GET    /api/audits/{id}       - poll current report/status
GET    /api/audits/{id}/stream - SSE stream of progress events
GET    /api/audits/{id}/pdf   - export the completed report as PDF
"""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse, Response

from app.agents.supervisor import run_audit
from app.core.store import create_report, get_report, update_report, subscribe, publish_progress
from app.models.schemas import AuditRequest, AuditReport, AuditStatus, AuditProgressEvent
from app.utils.pdf_export import render_report_pdf

router = APIRouter(prefix="/api/audits", tags=["audits"])


@router.post("", response_model=AuditReport, status_code=202)
async def start_audit(request: AuditRequest, background_tasks: BackgroundTasks):
    if not request.url.startswith(("http://", "https://")):
        raise HTTPException(400, "URL must start with http:// or https://")

    audit_id = str(uuid.uuid4())
    report = create_report(audit_id, request.url)
    background_tasks.add_task(_execute_audit, audit_id, request)
    return report


async def _execute_audit(audit_id: str, request: AuditRequest) -> None:
    try:
        publish_progress(AuditProgressEvent(
            audit_id=audit_id, status=AuditStatus.CRAWLING,
            message=f"Starting crawl of {request.url}", progress_pct=5,
        ))
        update_report(audit_id, status=AuditStatus.CRAWLING)

        final_state = await run_audit(
            url=request.url, audit_id=audit_id, max_pages=request.max_pages,
            categories=request.categories, respect_robots_txt=request.respect_robots_txt,
        )

        update_report(
            audit_id,
            status=AuditStatus.COMPLETED,
            overall_score=final_state.get("overall_score"),
            overall_grade=final_state.get("overall_grade"),
            category_scores=final_state.get("category_scores", []),
            pages_crawled=len(final_state.get("pages", [])),
            executive_summary=final_state.get("executive_summary"),
            pages=final_state.get("pages", []),
            completed_at=__import__("datetime").datetime.utcnow(),
        )
        publish_progress(AuditProgressEvent(
            audit_id=audit_id, status=AuditStatus.COMPLETED,
            message="Audit complete", progress_pct=100,
        ))
    except Exception as exc:  # noqa: BLE001 - must surface to client, not crash worker
        update_report(audit_id, status=AuditStatus.FAILED, error=str(exc))
        publish_progress(AuditProgressEvent(
            audit_id=audit_id, status=AuditStatus.FAILED,
            message=f"Audit failed: {exc}", progress_pct=0,
        ))


@router.get("/{audit_id}", response_model=AuditReport)
async def get_audit(audit_id: str):
    report = get_report(audit_id)
    if report is None:
        raise HTTPException(404, "Audit not found")
    return report


@router.get("/{audit_id}/stream")
async def stream_audit_progress(audit_id: str):
    if get_report(audit_id) is None:
        raise HTTPException(404, "Audit not found")

    queue = subscribe(audit_id)

    async def event_generator():
        report = get_report(audit_id)
        if report and report.status in (AuditStatus.COMPLETED, AuditStatus.FAILED):
            yield _sse_format(AuditProgressEvent(
                audit_id=audit_id, status=report.status,
                message="Audit already finished", progress_pct=100,
            ))
            return

        while True:
            try:
                event: AuditProgressEvent = await asyncio.wait_for(queue.get(), timeout=30)
                yield _sse_format(event)
                if event.status in (AuditStatus.COMPLETED, AuditStatus.FAILED):
                    break
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


def _sse_format(event: AuditProgressEvent) -> str:
    payload = event.model_dump(mode="json")
    return f"data: {json.dumps(payload)}\n\n"


@router.get("/{audit_id}/pdf")
async def export_audit_pdf(audit_id: str):
    report = get_report(audit_id)
    if report is None:
        raise HTTPException(404, "Audit not found")
    if report.status != AuditStatus.COMPLETED:
        raise HTTPException(409, "Audit not yet completed")

    pdf_bytes = render_report_pdf(report)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=websentry-{audit_id[:8]}.pdf"},
    )
