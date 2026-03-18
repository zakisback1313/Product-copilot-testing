"""
HTTP router for /admin endpoints.
Mounts at /admin in api/main.py.
"""
from fastapi import APIRouter, HTTPException, Request

from api.admin.schemas import (
    AdminSourceStatus,
    ClassificationOverrideRequest,
    PipelineMetrics,
    RefreshResult,
    ReviewQueueItem,
)

admin_router = APIRouter()


@admin_router.get("/sources", response_model=list[AdminSourceStatus])
def get_sources_status(request: Request) -> list[AdminSourceStatus]:
    """Return health summary for all configured data sources."""
    return request.app.state.admin_service.get_sources_status()


@admin_router.post(
    "/sources/{source_name}/refresh",
    response_model=RefreshResult,
    status_code=202,
)
def trigger_refresh(source_name: str, request: Request) -> RefreshResult:
    """
    Trigger a manual ingestion refresh for the specified source.

    Returns:
      202 — triggered or already_running
      429 — rate limited (within 10-minute cooldown)
    """
    result: RefreshResult = request.app.state.admin_service.trigger_refresh(source_name)
    if result.status == "rate_limited":
        raise HTTPException(
            status_code=429,
            detail={
                "status": result.status,
                "message": result.message,
                "next_eligible_at": result.next_eligible_at.isoformat()
                if result.next_eligible_at
                else None,
            },
        )
    return result


@admin_router.get("/metrics", response_model=PipelineMetrics)
def get_pipeline_metrics(request: Request) -> PipelineMetrics:
    """Return aggregated pipeline health metrics."""
    return request.app.state.admin_service.get_pipeline_metrics()


@admin_router.get("/review-queue", response_model=list[ReviewQueueItem])
def get_review_queue(request: Request) -> list[ReviewQueueItem]:
    """Return up to 50 low-confidence signals awaiting human review."""
    return request.app.state.admin_service.get_review_queue()


@admin_router.post(
    "/signals/{signal_id}/override",
    status_code=204,
)
def submit_override(
    signal_id: str,
    body: ClassificationOverrideRequest,
    request: Request,
) -> None:
    """
    Submit a human classification override for a signal.

    Returns:
      204 — override applied successfully
      422 — invalid label value (BR-A06)
      404 — signal_id not found
    """
    try:
        request.app.state.admin_service.submit_override(signal_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
