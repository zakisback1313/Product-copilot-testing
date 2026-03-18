"""
COMP-18: QueryRouter and use-case-specific query handlers.

Each handler encapsulates the filter logic, prompt selection, and
post-processing for one of the four product intelligence use cases.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_none

from api.query.schemas import (
    IntentClassificationResult,
    QueryRequest,
    SearchChunk,
    UseCaseLabel,
)
from api.utils import get_logger, LLMUnavailableError

if TYPE_CHECKING:
    from llm.llm_service import LLMService

logger = get_logger("api.query.handlers")

# ---------------------------------------------------------------------------
# QueryRouter — intent classification via LLM (DP-API-02)
# ---------------------------------------------------------------------------

class QueryRouter:
    """
    Routes a query to the correct use-case handler by calling LLMService.classify_intent().
    Applies tenacity retry: 2 attempts, no delay between them (DP-API-02).
    Falls back to UNKNOWN on exhausted retries.
    """

    async def route(
        self, query: str, llm_service: "LLMService"
    ) -> IntentClassificationResult:
        try:
            result = await self._classify_with_retry(query, llm_service)
        except Exception as exc:
            logger.warning("QueryRouter classification failed after retries: %s", exc)
            return IntentClassificationResult(
                use_case=UseCaseLabel.UNKNOWN,
                confidence=0.0,
                reasoning="classification_failed",
            )

        try:
            use_case = UseCaseLabel(result["use_case"])
        except (KeyError, ValueError):
            use_case = UseCaseLabel.UNKNOWN

        return IntentClassificationResult(
            use_case=use_case,
            confidence=float(result.get("confidence", 0.0)),
            reasoning=result.get("reasoning", ""),
        )

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_none(),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    async def _classify_with_retry(
        self, query: str, llm_service: "LLMService"
    ) -> dict:
        import asyncio
        # LLMService.classify_intent is sync — offload to thread pool (NFR-S01 note)
        return await asyncio.to_thread(llm_service.classify_intent, query)


# ---------------------------------------------------------------------------
# Base handler
# ---------------------------------------------------------------------------

class BaseHandler(ABC):
    """Abstract base for all use-case query handlers."""

    @abstractmethod
    def build_filters(self) -> dict:
        """Return source-type and any additional filters for knowledge retrieval."""

    @abstractmethod
    def get_prompt_name(self) -> str:
        """Return the key name of the Jinja2 template to use for synthesis."""

    def post_process(self, response_text: str, chunks: list[SearchChunk], **kwargs) -> str:
        """Optional post-processing hook.  Default: return response_text unchanged."""
        return response_text

    def pre_check(self, chunks: list[SearchChunk]) -> str | None:
        """
        Optional early-exit hook.  Return a string response to short-circuit
        the full synthesis pipeline, or None to proceed normally.
        """
        return None


# ---------------------------------------------------------------------------
# UC-01: Roadmap Synthesis
# ---------------------------------------------------------------------------

class RoadmapSynthesisHandler(BaseHandler):
    """
    Handles STR-014 — Roadmap Signal Synthesis.

    Retrieves from JSD + KLAS signals and synthesises top recurring themes
    to inform the product roadmap.
    """

    def build_filters(self) -> dict:
        return {
            "source_types": ["JIRA_JSD", "KLAS"],
            "exclude_status": ["unclassified"],
        }

    def get_prompt_name(self) -> str:
        return "roadmap_synthesis"

    def post_process(
        self, response_text: str, chunks: list[SearchChunk], **kwargs
    ) -> str:
        """
        Append a footnote if unclassified signals were excluded (BR-UC01).
        """
        unclassified_count: int = kwargs.get("unclassified_count", 0)
        if unclassified_count > 0:
            footnote = (
                f"\n\nNote: {unclassified_count} signal(s) could not be automatically "
                "classified and were excluded from this synthesis."
            )
            return response_text + footnote
        return response_text


# ---------------------------------------------------------------------------
# UC-02: Gap Detection
# ---------------------------------------------------------------------------

class RoadmapGapDetectionHandler(BaseHandler):
    """
    Handles STR-016 + STR-017 — Gap Detection (specific demand and all-gaps summary).

    Retrieves across all 5 source types; Jira IPD is the authoritative roadmap.
    """

    def build_filters(self) -> dict:
        return {
            "source_types": [
                "JIRA_JSD",
                "KLAS",
                "CONFLUENCE",
                "GOOGLE_DRIVE",
                "JIRA_IPD",
            ],
        }

    def get_prompt_name(self) -> str:
        return "gap_detection"

    def post_process(
        self, response_text: str, chunks: list[SearchChunk], **kwargs
    ) -> str:
        """
        Add pagination note when more than 10 gaps are identified (BR-UC02b).
        """
        gap_count: int = kwargs.get("gap_count", 0)
        if gap_count > 10:
            note = f"\n\nShowing 10 of {gap_count} identified gaps."
            return response_text + note
        return response_text


# ---------------------------------------------------------------------------
# UC-03: Lost Deal Analysis
# ---------------------------------------------------------------------------

class LostDealAnalysisHandler(BaseHandler):
    """
    Handles STR-018 + STR-019 — Lost Deal Analysis (single analysis + QoQ trends).

    Retrieves from Salesforce CRM data and KLAS analyst commentary.
    """

    def build_filters(self) -> dict:
        return {"source_types": ["SALESFORCE", "KLAS"]}

    def get_prompt_name(self) -> str:
        return "lost_deal_analysis"

    def pre_check(self, chunks: list[SearchChunk]) -> str | None:
        """
        Return an early response if no Salesforce deal records were found (BR-UC03).
        """
        salesforce_chunks = [c for c in chunks if c.source_type == "SALESFORCE"]
        if not salesforce_chunks:
            return (
                "No lost deal records were found for the specified criteria. "
                "Please verify the date range or product area filter and try again."
            )
        return None


# ---------------------------------------------------------------------------
# UC-04: Executive Insights
# ---------------------------------------------------------------------------

class ExecutiveInsightHandler(BaseHandler):
    """
    Handles STR-020 + STR-021 — Executive Insight Brief (point-in-time + QoQ).

    Retrieves across all 5 source types for a comprehensive strategic view.
    """

    def build_filters(self) -> dict:
        return {
            "source_types": [
                "JIRA_JSD",
                "KLAS",
                "SALESFORCE",
                "CONFLUENCE",
                "JIRA_IPD",
            ],
        }

    def get_prompt_name(self) -> str:
        return "executive_insights"


# ---------------------------------------------------------------------------
# Handler registry
# ---------------------------------------------------------------------------

HANDLER_MAP: dict[UseCaseLabel, BaseHandler] = {
    UseCaseLabel.ROADMAP_SYNTHESIS: RoadmapSynthesisHandler(),
    UseCaseLabel.GAP_DETECTION: RoadmapGapDetectionHandler(),
    UseCaseLabel.LOST_DEAL_ANALYSIS: LostDealAnalysisHandler(),
    UseCaseLabel.EXECUTIVE_INSIGHTS: ExecutiveInsightHandler(),
}
