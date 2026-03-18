"""
HTTP router for POST /query.

Mounts at /query in api/main.py.
"""
from fastapi import APIRouter, Request

from api.query.schemas import QueryRequest, QueryResponse

query_router = APIRouter()


@query_router.post("/", response_model=QueryResponse)
async def submit_query(body: QueryRequest, request: Request) -> QueryResponse:
    """
    Submit a natural-language product intelligence query.

    FastAPI performs Pydantic v2 validation on QueryRequest automatically
    and returns HTTP 422 with field-level errors on validation failure.
    """
    query_service = request.app.state.query_service
    return await query_service.handle(body)
