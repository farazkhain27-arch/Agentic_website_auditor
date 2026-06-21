"""
Audit Store
============
In-memory store for audit state/progress, sufficient for a single-instance
demo deployment. In a multi-instance production deployment this would be
backed by Redis (matching the NOC platform's Redis usage) so progress
events are visible across replicas -- noted in docs/DEPLOYMENT.md.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

from app.models.schemas import AuditReport, AuditStatus, AuditProgressEvent

_reports: dict[str, AuditReport] = {}
_subscribers: dict[str, list[asyncio.Queue]] = {}


def create_report(audit_id: str, url: str) -> AuditReport:
    report = AuditReport(
        audit_id=audit_id, url=url,
        started_at=datetime.utcnow(), status=AuditStatus.QUEUED,
    )
    _reports[audit_id] = report
    _subscribers[audit_id] = []
    return report


def get_report(audit_id: str) -> Optional[AuditReport]:
    return _reports.get(audit_id)


def update_report(audit_id: str, **fields) -> None:
    report = _reports.get(audit_id)
    if report is None:
        return
    for key, value in fields.items():
        setattr(report, key, value)


def subscribe(audit_id: str) -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue()
    _subscribers.setdefault(audit_id, []).append(queue)
    return queue


def publish_progress(event: AuditProgressEvent) -> None:
    for queue in _subscribers.get(event.audit_id, []):
        queue.put_nowait(event)
