"""
SVC-04: QueryOrchestrationService — orchestrates the full query lifecycle.

Implements the 9-step query pipeline:
  1. Validate request
  2. Classify intent (QueryRouter)
  3. Select handler
  4. Pre-check (early-exit for data-absent cases)
  5. Retrieve chunks (knowledge layer search with retry)
  6. Get freshness info (with retry)
  7. Render prompt (Jinja2 template)
  8. Synthesise with LLM (with retry)
  9. Post-process and build response

Also manages the rolling error-rate counter that fires an alert webhook
when ≥ QUERY_ERROR_ALERT_THRESHOLD failures occur within 5 minutes (DP-API-03).
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Optional

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_fixed,
    wait_none,
)

from api.query.handlers import HANDLER_MAP, QueryRouter
from api.query.schemas import (
    Citation,
    FreshnessWarning,
    IntentClassificationResult,
    QueryRequest,
    QueryResponse,
    SearchChunk,
    UseCaseLabel,
)
from api.utils import KnowledgeUnavailableError, LLMUnavailableError, get_logger

if TYPE_CHECKING:
    from jinja2 import Template
    from llm.llm_service import LLMService

logger = get_logger("api.query.service")

_ALERT_WINDOW_SECONDS = 300  # 5-minute rolling window (DP-API-03)


class QueryOrchestrationService:
    """
    Coordinates the end-to-end query pipeline (SVC-04).

    Parameters
    ----------
    llm_service:
        Shared LLM client (classify_intent + synthesize).
    search_engine:
        Knowledge layer search service (direct Python import, UNIT-03).
    citation_engine:
        Builds Citation objects from raw search chunks.
    freshness_tracker:
        Source freshness service (direct Python import, UNIT-03).
    prompt_templates:
        Dict of {name: jinja2.Template} loaded at startup (DP-API-10).
    """

    def __init__(
        self,
        llm_service: "LLMService",
        search_engine: Any,
        citation_engine: Any,
        freshness_tracker: Any,
        prompt_templates: dict[str, "Template"],
    ) -> None:
        self._llm = llm_service
        self._search = search_engine
        self._citations = citation_engine
        self._freshness = freshness_tracker
        self._templates = prompt_templates
        self._router = QueryRouter()

        # Rolling error counter (DP-API-03)
        self._failure_timestamps: deque[datetime] = deque()
        self._alert_threshold: int = int(
            os.environ.get("QUERY_ERROR_ALERT_THRESHOLD", "3")
        )
        self._alert_webhook_url: Optional[str] = os.environ.get("ALERT_WEBHOOK_URL")
        self._top_k: int = int(os.environ.get("SYNTHESIS_TOP_K", "20"))
        self._overall_timeout: float = float(
            os.environ.get("QUERY_OVERALL_TIMEOUT_SEC", "30")
        )

    # ------------------------------------------------------------------
    # Error counter (DP-API-03)
    # ------------------------------------------------------------------

    def _record_failure_and_check_alert(self) -> None:
        """
        Append a failure timestamp, evict entries outside the 5-minute window,
        and fire the alert webhook if the threshold is reached.
        After firing, the deque is cleared so we don't spam alerts.
        """
        now = datetime.now(tz=timezone.utc)
        cutoff = now - timedelta(seconds=_ALERT_WINDOW_SECONDS)
        while self._failure_timestamps and self._failure_timestamps[0] < cutoff:
            self._failure_timestamps.popleft()

        self._failure_timestamps.append(now)

        if len(self._failure_timestamps) >= self._alert_threshold:
            self._fire_alert()
            self._failure_timestamps.clear()

    def _fire_alert(self) -> None:
        if not self._alert_webhook_url:
            logger.warning(
                "Error threshold reached but ALERT_WEBHOOK_URL is not configured"
            )
            return
        try:
            with httpx.Client(timeout=5.0) as client:
                client.post(
                    self._alert_webhook_url,
                    json={
                        "alert": "query_error_threshold_exceeded",
                        "threshold": self._alert_threshold,
                        "window_seconds": _ALERT_WINDOW_SECONDS,
                        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
                    },
                )
            logger.warning(
                "Alert fired: %s failures in %s seconds",
                self._alert_threshold,
                _ALERT_WINDOW_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to send alert webhook: %s", exc)

    # ------------------------------------------------------------------
    # Retry-wrapped knowledge/LLM calls (DP-API-01, DP-API-02)
    # ------------------------------------------------------------------

    async def _search_with_retry(
        self, query: str, filters: dict, top_k: int
    ) -> list[SearchChunk]:
        """3 attempts, 1 s fixed delay (DP-API-01)."""

        @retry(
            stop=stop_after_attempt(3),
            wait=wait_fixed(1),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )
        async def _attempt():
            result = await asyncio.to_thread(
                self._search.search, query, filters, top_k
            )
            return [SearchChunk(**c) if isinstance(c, dict) else c for c in result]

        return await _attempt()

    async def _get_freshness_with_retry(self) -> list[Any]:
        """3 attempts, 1 s fixed delay (DP-API-01)."""

        @retry(
            stop=stop_after_attempt(3),
            wait=wait_fixed(1),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )
        async def _attempt():
            return await asyncio.to_thread(self._freshness.get_all_freshness)

        return await _attempt()

    async def _synthesize_with_retry(
        self, prompt: str, max_tokens: int = 800
    ) -> str:
        """2 attempts, no delay between (DP-API-02)."""

        @retry(
            stop=stop_after_attempt(2),
            wait=wait_none(),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )
        async def _attempt():
            return await asyncio.to_thread(self._llm.synthesize, prompt, max_tokens)

        return await _attempt()

    # ------------------------------------------------------------------
    # Freshness helpers
    # ------------------------------------------------------------------

    def _build_freshness_label(self, freshness_records: list[Any]) -> str:
        """BR-F02: 'Up to date' unless any source is stale."""
        if any(getattr(r, "is_stale", False) for r in freshness_records):
            return "Some sources may be stale"
        return "Up to date"

    def _build_freshness_warnings(
        self, freshness_records: list[Any]
    ) -> list[FreshnessWarning]:
        warnings = []
        for r in freshness_records:
            if getattr(r, "is_stale", False):
                warnings.append(
                    FreshnessWarning(
                        source_name=getattr(r, "source_name", "unknown"),
                        last_refreshed=str(getattr(r, "last_refreshed", None)),
                        staleness_hours=float(getattr(r, "staleness_hours", 0)),
                        warning_message=(
                            f"{getattr(r, 'source_name', 'Source')} data may be outdated."
                        ),
                    )
                )
        return warnings

    # ------------------------------------------------------------------
    # Main handle method
    # ------------------------------------------------------------------

    async def handle(self, request: QueryRequest) -> QueryResponse:
        """
        Execute the full 9-step query pipeline.

        Returns a QueryResponse regardless of errors — callers always
        receive a structured response (BR-LLM04, BR-LLM05).
        """
        t_start = time.perf_counter()
        query_hash = hashlib.sha256(request.query.encode()).hexdigest()[:16]

        # Step 1: log query arrival (never log raw query — SECURITY-03)
        logger.debug(
            "query_start query_hash=%s product_area=%s",
            query_hash,
            request.product_area,
        )

        try:
            # Step 2: classify intent
            t0 = time.perf_counter()
            intent: IntentClassificationResult = await self._router.route(
                request.query, self._llm
            )
            logger.debug(
                "stage=intent query_hash=%s use_case=%s ms=%d",
                query_hash,
                intent.use_case,
                int((time.perf_counter() - t0) * 1000),
            )

            # Step 3: select handler
            handler = HANDLER_MAP.get(intent.use_case)

            # Unknown or no handler — return clarification response (BR-LLM05)
            if handler is None or intent.use_case == UseCaseLabel.UNKNOWN:
                return QueryResponse(
                    response_text=(
                        "I'm not sure how to answer that question. "
                        "Try asking about roadmap themes, feature gaps, "
                        "lost deals, or a strategic executive summary."
                    ),
                    use_case=UseCaseLabel.UNKNOWN,
                )

            filters = handler.build_filters()
            if request.product_area:
                filters["product_area"] = request.product_area
            if request.date_range:
                filters["date_range"] = {
                    "start_date": str(request.date_range.start_date),
                    "end_date": str(request.date_range.end_date),
                }

            # Step 4: retrieve chunks
            t0 = time.perf_counter()
            try:
                chunks: list[SearchChunk] = await self._search_with_retry(
                    request.query, filters, self._top_k
                )
            except Exception as exc:
                self._record_failure_and_check_alert()
                raise KnowledgeUnavailableError(str(exc)) from exc

            logger.debug(
                "stage=search query_hash=%s chunks=%d ms=%d",
                query_hash,
                len(chunks),
                int((time.perf_counter() - t0) * 1000),
            )

            # Step 5: pre-check (handler-specific early exit)
            early_response = handler.pre_check(chunks)
            if early_response is not None:
                return QueryResponse(
                    response_text=early_response,
                    use_case=intent.use_case,
                )

            # No results at all → BR-LLM05
            if not chunks:
                return QueryResponse(
                    response_text=(
                        "No relevant information was found for your query. "
                        "The data sources may not contain records matching your criteria."
                    ),
                    use_case=intent.use_case,
                )

            # Step 6: freshness
            t0 = time.perf_counter()
            try:
                freshness_records = await self._get_freshness_with_retry()
            except Exception as exc:
                self._record_failure_and_check_alert()
                raise KnowledgeUnavailableError(str(exc)) from exc

            logger.debug(
                "stage=freshness query_hash=%s ms=%d",
                query_hash,
                int((time.perf_counter() - t0) * 1000),
            )

            freshness_label = self._build_freshness_label(freshness_records)
            freshness_warnings = self._build_freshness_warnings(freshness_records)

            # Step 7: render prompt
            template = self._templates.get(handler.get_prompt_name())
            if template is None:
                logger.error(
                    "Missing template '%s' for query_hash=%s",
                    handler.get_prompt_name(),
                    query_hash,
                )
                return QueryResponse(
                    response_text=(
                        "The system encountered a configuration error. "
                        "Please contact the administrator."
                    ),
                    use_case=intent.use_case,
                )

            prompt = template.render(
                query=request.query,
                product_area=request.product_area,
                date_range=request.date_range,
                chunks=[c.model_dump() for c in chunks],
            )

            # Step 8: synthesise
            t0 = time.perf_counter()
            try:
                response_text = await self._synthesize_with_retry(prompt)
            except Exception as exc:
                self._record_failure_and_check_alert()
                raise LLMUnavailableError(str(exc)) from exc

            logger.debug(
                "stage=synthesis query_hash=%s ms=%d",
                query_hash,
                int((time.perf_counter() - t0) * 1000),
            )

            # Step 9: post-process
            response_text = handler.post_process(response_text, chunks)

            # Build citations from knowledge layer
            citations: list[Citation] = []
            try:
                raw_citations = await asyncio.to_thread(
                    self._citations.build_citations, chunks
                )
                citations = [
                    Citation(**c) if isinstance(c, dict) else c
                    for c in raw_citations
                ]
            except Exception as exc:  # noqa: BLE001
                logger.warning("Citation build failed (non-fatal): %s", exc)

            logger.debug(
                "query_complete query_hash=%s total_ms=%d",
                query_hash,
                int((time.perf_counter() - t_start) * 1000),
            )

            return QueryResponse(
                response_text=response_text,
                citations=citations,
                freshness_label=freshness_label,
                freshness_warnings=freshness_warnings,
                use_case=intent.use_case,
            )

        except KnowledgeUnavailableError:
            return QueryResponse(
                response_text=(
                    "The knowledge service is temporarily unavailable. "
                    "Please try again in a moment."
                ),
                use_case=getattr(intent, "use_case", UseCaseLabel.UNKNOWN)
                if "intent" in dir()
                else UseCaseLabel.UNKNOWN,
            )

        except LLMUnavailableError:
            return QueryResponse(
                response_text=(
                    "The AI synthesis service is temporarily unavailable. "
                    "Please try again in a moment."
                ),
                use_case=getattr(intent, "use_case", UseCaseLabel.UNKNOWN)
                if "intent" in dir()
                else UseCaseLabel.UNKNOWN,
            )

        except Exception as exc:  # noqa: BLE001
            self._record_failure_and_check_alert()
            logger.error(
                "Unexpected error in query pipeline query_hash=%s: %s",
                query_hash,
                exc,
            )
            return QueryResponse(
                response_text=(
                    "An unexpected error occurred. Please try again."
                ),
                use_case=UseCaseLabel.UNKNOWN,
            )
