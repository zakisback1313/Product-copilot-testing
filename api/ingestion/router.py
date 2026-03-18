"""
HTTP router for /ingestion endpoints.
Mounts at /ingestion in api/main.py.

Endpoints:
  POST /trigger/{source_name}    — manual ingestion trigger proxy to AdminService
  POST /index/{source_name}      — knowledge indexing trigger (Q1=B decision)
                                   Called by EnrichmentService after enrichment.
                                   Returns HTTP 202 immediately; runs indexing as
                                   a FastAPI BackgroundTask (INF-API-03).
"""
from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse

ingestion_router = APIRouter()


@ingestion_router.post("/trigger/{source_name}", status_code=202)
def trigger_ingestion(source_name: str, request: Request):
    """
    Proxy manual ingestion trigger to AdminService.
    Returns RefreshResult from AdminService.trigger_refresh().
    """
    result = request.app.state.admin_service.trigger_refresh(source_name)
    return result


@ingestion_router.post("/index/{source_name}", status_code=202)
async def trigger_indexing(
    source_name: str,
    request: Request,
    background_tasks: BackgroundTasks,
) -> JSONResponse:
    """
    Trigger knowledge indexing for the specified source as a background task.

    This endpoint is called by EnrichmentService (UNIT-02) after it finishes
    enriching signals for a source (INF-API-03, Q1=B).

    Returns HTTP 202 immediately; indexing runs asynchronously.
    """
    indexing_service = request.app.state.indexing_service
    background_tasks.add_task(indexing_service.index_for_source, source_name)
    return JSONResponse(
        status_code=202,
        content={
            "status": "accepted",
            "source_name": source_name,
            "message": "Indexing task queued.",
        },
    )
