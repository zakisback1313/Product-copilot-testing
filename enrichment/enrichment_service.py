"""
EnrichmentService — top-level orchestrator for the enrichment pipeline (LC-ENC-07).

Instantiated once; called by IngestionOrchestrationService after each successful
connector run (push trigger, BR-ENC-001).
"""

import os
import uuid
from datetime import datetime

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.base import get_session
from enrichment.analyzers.sentiment_analyzer import SentimentAnalyzer
from enrichment.classifiers.product_mapper import ProductMapper
from enrichment.classifiers.signal_classifier import SignalClassifier
from enrichment.clustering.theme_clusterer import ThemeClusterer
from enrichment.db_utils import sanitize_error, write_with_retry
from enrichment.extractors.persona_extractor import PersonaExtractor
from enrichment.models import (
    EnrichmentOverallStatus,
    EnrichmentRun,
    EnrichmentRunStatus,
    EnrichmentStatus,
    EnrichmentTrigger,
    SignalClassification,
    SignalPersonaExtraction,
    SignalProductMapping,
    SignalSentiment,
    SignalThemeAssignment,
    SignalType,
    SentimentLabel,
)
from ingestion.alert import AlertWebhookService
from ingestion.logging_config import get_logger
from ingestion.models import RawSignal
from llm.llm_service import LLMService

logger = get_logger(__name__)


class EnrichmentService:
    """
    Orchestrates the 5-step enrichment pipeline for RawSignal records.

    Design patterns applied:
    - DP-ENC-03: Single session per signal (opened in _enrich_single_signal)
    - DP-ENC-04: All components instantiated once at __init__ (singletons)
    - DP-ENC-05: Per-step exception isolation — pipeline never aborts on step failure
    - DP-ENC-07: Webhook alert on FAILED enrichment run
    - BR-ENC-001: Called by IngestionOrchestrationService after successful connector runs
    - BR-ENC-002: Only RawSignal records are enriched; RawDocument records are not
    - BR-ENC-003: If unavailable (exception), caller logs WARNING and continues
    """

    def __init__(self, engine) -> None:
        self._engine = engine
        self._llm = LLMService()
        self._classifier = SignalClassifier(self._llm)
        self._product_mapper = ProductMapper(self._llm)
        self._theme_clusterer = ThemeClusterer(self._llm, engine)
        self._persona_extractor = PersonaExtractor(self._llm)
        self._sentiment_analyzer = SentimentAnalyzer(self._llm)
        self._alert = AlertWebhookService()
        self._knowledge_service_url = os.environ.get(
            "KNOWLEDGE_SERVICE_URL", "http://api:8000"
        )

    def enrich_signals(
        self,
        signal_ids: list[uuid.UUID],
        triggered_by: EnrichmentTrigger = EnrichmentTrigger.INGESTION_PUSH,
        source_name: str | None = None,
    ) -> None:
        """
        Enrich a list of signals by signal_id.
        Creates an EnrichmentRun audit record. Processes signals one at a time (Q2=A).
        """
        if not signal_ids:
            return

        with get_session() as run_session:
            run = EnrichmentRun(
                id=uuid.uuid4(),
                triggered_by=triggered_by,
                source_name=source_name,
                started_at=datetime.utcnow(),
                status=EnrichmentRunStatus.RUNNING,
            )
            run_session.add(run)
            run_session.commit()
            run_id = run.id

        logger.info(
            "EnrichmentRun %s started: %d signals to process", run_id, len(signal_ids)
        )

        for signal_id in signal_ids:
            with get_session() as session:
                signal = session.get(RawSignal, signal_id)
                if signal is None:
                    logger.warning("Signal %s not found — skipping", signal_id)
                    continue
                self._enrich_single_signal(signal, run_id, session)

        # Deferred cluster labeling — runs once after per-signal loop
        with get_session() as session:
            self._theme_clusterer.label_unlabeled_clusters(session)
            session.commit()

        self._finalize_run(run_id)

        if source_name:
            self._trigger_indexing(source_name)

    def _enrich_single_signal(
        self, signal: RawSignal, run_id: uuid.UUID, session: Session
    ) -> None:
        """
        Run all 5 enrichment steps for one signal.

        - Skips if already enriched (BR-ENC-006)
        - Each step is independently try/except'd (BR-ENC-008, DP-ENC-05)
        - is_enriched=True set regardless of step outcomes (BR-ENC-005)
        - Single session shared across all steps; committed once at end (DP-ENC-03)
        """
        # Skip already-enriched signals (BR-ENC-006)
        if signal.is_enriched:
            logger.debug("Signal %s already enriched — skipping", signal.id)
            return

        completed_steps: list[str] = []
        failed_steps: list[dict] = []

        # ------------------------------------------------------------------
        # Step 1: Classification (COMP-07, STR-006)
        # ------------------------------------------------------------------
        try:
            # Respect human override — do not re-classify if override exists (BR-ENC-012)
            existing = session.get(SignalClassification, signal.id)
            if existing and existing.is_human_override:
                completed_steps.append("classification")
                logger.debug("Signal %s has human override — skipping classification", signal.id)
            else:
                result = self._classifier.classify(signal.raw_text)
                write_with_retry(
                    session,
                    SignalClassification(
                        signal_id=signal.id,
                        signal_type=SignalType(result.signal_type),
                        confidence_score=result.confidence_score,
                        raw_llm_response=result.raw_llm_response,
                        classified_at=datetime.utcnow(),
                        is_human_override=False,
                    ),
                )
                completed_steps.append("classification")
                logger.debug("Signal %s classified: %s (%.2f)", signal.id, result.signal_type, result.confidence_score)
        except Exception as exc:
            err = sanitize_error(exc)
            logger.warning("Signal %s classification failed: %s", signal.id, err)
            failed_steps.append({"step": "classification", "error": err})

        # ------------------------------------------------------------------
        # Step 2: Product Mapping (COMP-08, STR-007)
        # ------------------------------------------------------------------
        try:
            result = self._product_mapper.map(signal.raw_text)
            write_with_retry(
                session,
                SignalProductMapping(
                    signal_id=signal.id,
                    product_area=result.product_area,
                    classified_at=datetime.utcnow(),
                ),
            )
            completed_steps.append("product_mapping")
            logger.debug("Signal %s product area: %s", signal.id, result.product_area)
        except Exception as exc:
            err = sanitize_error(exc)
            logger.warning("Signal %s product mapping failed: %s", signal.id, err)
            failed_steps.append({"step": "product_mapping", "error": err})

        # ------------------------------------------------------------------
        # Step 3: Theme Clustering (COMP-09, STR-008)
        # Embedding failure skips entire theme step (BR-ENC-018)
        # ------------------------------------------------------------------
        try:
            embedding = self._llm.get_embedding(signal.raw_text)
            cluster_id = self._theme_clusterer.assign_or_create(signal.id, embedding, session)
            completed_steps.append("theme_clustering")
            logger.debug("Signal %s assigned to cluster %s", signal.id, cluster_id)
        except Exception as exc:
            err = sanitize_error(exc)
            logger.warning("Signal %s theme clustering failed: %s", signal.id, err)
            failed_steps.append({"step": "theme_clustering", "error": err})

        # ------------------------------------------------------------------
        # Step 4: Persona Extraction (COMP-10, STR-009)
        # ------------------------------------------------------------------
        try:
            result = self._persona_extractor.extract(signal.raw_text)
            write_with_retry(
                session,
                SignalPersonaExtraction(
                    signal_id=signal.id,
                    personas=result.personas,
                    topics=result.topics,
                    extracted_at=datetime.utcnow(),
                ),
            )
            completed_steps.append("persona_extraction")
            logger.debug("Signal %s personas: %s", signal.id, result.personas)
        except Exception as exc:
            err = sanitize_error(exc)
            logger.warning("Signal %s persona extraction failed: %s", signal.id, err)
            failed_steps.append({"step": "persona_extraction", "error": err})

        # ------------------------------------------------------------------
        # Step 5: Sentiment Analysis (COMP-11, STR-010)
        # ------------------------------------------------------------------
        try:
            result = self._sentiment_analyzer.analyze(signal.raw_text)
            write_with_retry(
                session,
                SignalSentiment(
                    signal_id=signal.id,
                    sentiment_label=SentimentLabel(result.sentiment_label),
                    sentiment_score=result.sentiment_score,
                    analyzed_at=datetime.utcnow(),
                ),
            )
            completed_steps.append("sentiment_analysis")
            logger.debug("Signal %s sentiment: %s (%.3f)", signal.id, result.sentiment_label, result.sentiment_score)
        except Exception as exc:
            err = sanitize_error(exc)
            logger.warning("Signal %s sentiment analysis failed: %s", signal.id, err)
            failed_steps.append({"step": "sentiment_analysis", "error": err})

        # ------------------------------------------------------------------
        # Finalize signal enrichment (BR-ENC-005, BR-ENC-009)
        # ------------------------------------------------------------------
        if not failed_steps:
            overall_status = EnrichmentOverallStatus.COMPLETE
        elif completed_steps:
            overall_status = EnrichmentOverallStatus.PARTIAL
        else:
            overall_status = EnrichmentOverallStatus.FAILED

        write_with_retry(
            session,
            EnrichmentStatus(
                signal_id=signal.id,
                overall_status=overall_status,
                completed_steps=completed_steps,
                failed_steps=failed_steps or None,
                enriched_at=datetime.utcnow(),
                attempt_count=1,
            ),
        )

        # Always set is_enriched=True after attempt (BR-ENC-005)
        signal.is_enriched = True
        session.merge(signal)
        session.commit()

        logger.info(
            "Signal %s enriched: %s (%d/%d steps)",
            signal.id, overall_status.value,
            len(completed_steps), len(completed_steps) + len(failed_steps),
        )

    def _trigger_indexing(self, source_name: str) -> None:
        """
        HTTP POST to Knowledge Service to trigger indexing after enrichment.
        Never raises — logs WARNING on failure (BR-ENC-003 pattern).
        """
        url = f"{self._knowledge_service_url}/ingestion/index/{source_name}"
        try:
            response = requests.post(url, timeout=5)
            response.raise_for_status()
            logger.info("Indexing triggered for source=%s via knowledge service", source_name)
        except Exception as exc:
            logger.warning(
                "Failed to trigger indexing for source=%s: %s: %s",
                source_name, type(exc).__name__, exc,
            )

    def _finalize_run(self, run_id: uuid.UUID) -> None:
        """
        Update EnrichmentRun status based on per-signal outcomes.
        Alert on FAILED run (NFR-ENC-ALERT-01, DP-ENC-07).
        """
        with get_session() as session:
            run = session.get(EnrichmentRun, run_id)
            if run is None:
                return

            statuses = (
                session.execute(
                    select(EnrichmentStatus)
                )
                .scalars()
                .all()
            )

            # Count statuses for signals processed in this run
            # (simplified for PoC — counts all enrichment statuses)
            complete = sum(1 for s in statuses if s.overall_status == EnrichmentOverallStatus.COMPLETE)
            partial = sum(1 for s in statuses if s.overall_status == EnrichmentOverallStatus.PARTIAL)
            failed = sum(1 for s in statuses if s.overall_status == EnrichmentOverallStatus.FAILED)
            total = complete + partial + failed

            run.completed_at = datetime.utcnow()
            run.signals_attempted = total
            run.signals_complete = complete
            run.signals_partial = partial
            run.signals_failed = failed

            if total == 0 or failed == total:
                run.status = EnrichmentRunStatus.FAILED
            elif partial > 0 or failed > 0:
                run.status = EnrichmentRunStatus.PARTIAL
            else:
                run.status = EnrichmentRunStatus.SUCCESS

            session.merge(run)
            session.commit()

            logger.info(
                "EnrichmentRun %s complete: status=%s complete=%d partial=%d failed=%d",
                run_id, run.status.value, complete, partial, failed,
            )

            if run.status == EnrichmentRunStatus.FAILED:
                self._alert.notify_stale(
                    source_name="enrichment",
                    run_id=str(run_id),
                )
