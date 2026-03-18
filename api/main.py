"""
COMP-17: FastAPI application entry point for the Product Copilot API.

Startup sequence (LC-01):
  1. Initialise DB (create tables if needed)
  2. Connect to Milvus
  3. Instantiate LLMService
  4. Instantiate knowledge layer components (direct imports — Q15=B)
  5. Instantiate QueryOrchestrationService + AdminService + KnowledgeIndexingService
  6. Load Jinja2 prompt templates (DP-API-10 — fatal on missing template)

Middleware stack (outermost → innermost):
  SecurityHeadersMiddleware → StructuredLoggingMiddleware →
  RequestSizeLimitMiddleware → CORSMiddleware

Router mounts:
  /query        — query_router (POST /)
  /admin        — admin_router
  /ingestion    — ingestion_router
"""
import os
from pathlib import Path

import jinja2
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api.admin.router import admin_router
from api.ingestion.router import ingestion_router
from api.middleware.logging_middleware import StructuredLoggingMiddleware
from api.middleware.request_size import RequestSizeLimitMiddleware
from api.middleware.security_headers import SecurityHeadersMiddleware
from api.query.router import query_router
from api.utils import get_logger, sanitize_error

logger = get_logger("api.main")

# ---------------------------------------------------------------------------
# Prompt template names required at startup (DP-API-10)
# ---------------------------------------------------------------------------
_REQUIRED_TEMPLATES = [
    "intent_classification",
    "roadmap_synthesis",
    "gap_detection",
    "lost_deal_analysis",
    "executive_insights",
]
_PROMPTS_DIR = Path(__file__).parent.parent / "llm" / "prompts"

# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Innovaccer Product Copilot API",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# Middleware (outermost first — added last = outermost in Starlette)
# ---------------------------------------------------------------------------

# CORS — innermost (applied first)
_allowed_origins_raw = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000")
_allowed_origins = [o.strip() for o in _allowed_origins_raw.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(StructuredLoggingMiddleware)
app.add_middleware(SecurityHeadersMiddleware)


# ---------------------------------------------------------------------------
# Global exception handler (DP-API-08 / SECURITY-15)
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Catch-all handler: never leak raw exception details to the caller.
    Logs the sanitised error internally; returns a generic 500 response.
    """
    safe_msg = sanitize_error(exc)
    logger.error("Unhandled exception path=%s error=%s", request.url.path, safe_msg)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal error occurred. Please try again."},
    )


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_event() -> None:
    """
    Full startup sequence per LC-01.
    Aborts (raises) if any critical dependency fails — container will restart.
    """
    # Step 1: DB
    logger.info("startup: initialising database")
    from db.base import init_db, get_engine
    _init_db_with_all_models()
    engine = get_engine()

    # Step 2: Milvus
    logger.info("startup: connecting to Milvus")
    from pymilvus import connections
    connections.connect(
        alias="default",
        host=os.environ.get("MILVUS_HOST", "milvus"),
        port=int(os.environ.get("MILVUS_PORT", 19530)),
    )

    # Step 3: LLMService
    logger.info("startup: instantiating LLMService")
    from llm.llm_service import LLMService
    llm_service = LLMService()

    # Step 4: Knowledge layer components (direct imports — combined container)
    logger.info("startup: instantiating knowledge layer")
    from knowledge.indexer import MilvusIndexer
    from knowledge.search import HybridSearchEngine
    from knowledge.citation_engine import CitationEngine
    from knowledge.freshness_tracker import FreshnessTracker
    from knowledge.indexing_service import KnowledgeIndexingService

    milvus_indexer = MilvusIndexer()
    search_engine = HybridSearchEngine(llm=llm_service, milvus=milvus_indexer, engine=engine)
    citation_engine = CitationEngine(engine=engine)
    freshness_tracker = FreshnessTracker(engine=engine)
    indexing_service = KnowledgeIndexingService(engine=engine)

    # Step 5: Application services
    logger.info("startup: loading Jinja2 prompt templates")
    prompt_templates = _load_templates()

    logger.info("startup: instantiating application services")
    from api.query.query_service import QueryOrchestrationService
    from api.admin.admin_service import AdminService

    query_service = QueryOrchestrationService(
        llm_service=llm_service,
        search_engine=search_engine,
        citation_engine=citation_engine,
        freshness_tracker=freshness_tracker,
        prompt_templates=prompt_templates,
    )

    # Milvus collection for admin metrics (optional — may not exist yet)
    try:
        from pymilvus import Collection
        milvus_signals_col = Collection("signals_index")
    except Exception:  # noqa: BLE001
        milvus_signals_col = None

    admin_service = AdminService(milvus_client=milvus_signals_col)

    # Step 6: Store on app.state (accessible in all route handlers)
    app.state.query_service = query_service
    app.state.admin_service = admin_service
    app.state.indexing_service = indexing_service

    logger.info("startup: complete — API ready on port 8000")


def _init_db_with_all_models() -> None:
    """
    Import all model modules so their tables are registered with Base.metadata
    before create_all() is called.  Then call init_db() which does create_all().
    """
    import ingestion.models   # noqa: F401
    import enrichment.models  # noqa: F401
    import knowledge.models   # noqa: F401
    from db.base import init_db
    init_db()


def _load_templates() -> dict:
    """
    Load all required Jinja2 templates from llm/prompts/ at startup (DP-API-10).
    autoescape=True for security.
    Raises RuntimeError if any required template is missing — halts startup.
    """
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(_PROMPTS_DIR)),
        autoescape=True,
        keep_trailing_newline=True,
    )
    templates: dict = {}
    for name in _REQUIRED_TEMPLATES:
        filename = f"{name}.j2"
        try:
            templates[name] = env.get_template(filename)
        except jinja2.TemplateNotFound:
            raise RuntimeError(
                f"Required Jinja2 template '{filename}' not found in {_PROMPTS_DIR}. "
                "Cannot start API."
            )
    logger.info("startup: loaded %d prompt templates", len(templates))
    return templates


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

app.include_router(query_router, prefix="/query", tags=["query"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
app.include_router(ingestion_router, prefix="/ingestion", tags=["ingestion"])


@app.get("/health", tags=["health"])
async def health() -> dict:
    """Liveness probe — always returns 200 if the process is running."""
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Static files — React build served in production (UNIT-05)
# ---------------------------------------------------------------------------

_STATIC_DIR = Path(__file__).parent.parent / "frontend" / "dist"
if _STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_STATIC_DIR), html=True), name="static")
