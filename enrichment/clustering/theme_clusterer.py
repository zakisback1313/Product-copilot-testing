"""
ThemeClusterer — assigns signals to theme clusters via cosine similarity (COMP-09, STR-008).
Centroids stored as JSON float arrays in PostgreSQL (no Milvus in UNIT-02).
"""

import os
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from enrichment.clustering.cosine import cosine_distance, running_mean_centroid
from enrichment.models import SignalThemeAssignment, ThemeCluster
from ingestion.logging_config import get_logger
from llm.llm_service import LLMService

logger = get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
_DEFAULT_THRESHOLD = 0.3


class ConfigurationError(Exception):
    pass


class ThemeClusterer:
    """
    Assigns each signal to the nearest theme cluster or creates a new one.

    Rules applied:
    - BR-ENC-015: Distance threshold from THEME_CLUSTER_DISTANCE_THRESHOLD env var
    - BR-ENC-016: Centroid updated via online running mean
    - BR-ENC-017: New clusters get "Theme-{6-char-hex}" placeholder label
    - BR-ENC-018: Embedding failure skips theme clustering step (handled by caller try/except)
    - TSD-ENC-04: label_cluster.txt prompt loaded at init
    """

    def __init__(self, llm: LLMService, engine) -> None:
        self._llm = llm
        self._engine = engine
        self._threshold = float(
            os.environ.get("THEME_CLUSTER_DISTANCE_THRESHOLD", _DEFAULT_THRESHOLD)
        )
        prompt_path = _PROMPTS_DIR / "label_cluster.txt"
        if not prompt_path.exists():
            raise ConfigurationError(f"Missing prompt file: {prompt_path}")
        self._label_prompt_template = prompt_path.read_text(encoding="utf-8")

    def assign_or_create(
        self,
        signal_id: uuid.UUID,
        embedding: list[float],
        session: Session,
    ) -> uuid.UUID:
        """
        Assign signal to nearest cluster or create a new one.
        Returns the cluster_id assigned.
        """
        clusters = session.execute(select(ThemeCluster)).scalars().all()

        if not clusters:
            cluster = self._create_new_cluster(embedding, session)
            distance = 0.0
        else:
            nearest, distance = self._find_nearest(embedding, clusters)
            if distance <= self._threshold:
                cluster = nearest
                self._update_centroid(cluster, embedding, session)
                logger.debug(
                    "Signal %s assigned to cluster %s (distance=%.4f)",
                    signal_id, cluster.id, distance,
                )
            else:
                cluster = self._create_new_cluster(embedding, session)
                distance = 0.0
                logger.debug(
                    "Signal %s created new cluster %s (nearest distance=%.4f > threshold=%.4f)",
                    signal_id, cluster.id, distance, self._threshold,
                )

        assignment = SignalThemeAssignment(
            signal_id=signal_id,
            cluster_id=cluster.id,
            distance_score=distance,
            assigned_at=datetime.utcnow(),
        )
        session.merge(assignment)
        return cluster.id

    def label_unlabeled_clusters(self, session: Session) -> None:
        """
        Assign meaningful labels to clusters with default placeholder labels (BR-ENC-017).
        Called once at end of each enrichment run.
        """
        clusters = session.execute(select(ThemeCluster)).scalars().all()
        unlabeled = [c for c in clusters if c.label.startswith("Theme-")]

        if not unlabeled:
            return

        logger.info("Labeling %d unlabeled theme clusters", len(unlabeled))

        for cluster in unlabeled:
            try:
                # Fetch up to 5 sample signals for this cluster
                from enrichment.models import SignalThemeAssignment
                from ingestion.models import RawSignal

                assignments = (
                    session.execute(
                        select(SignalThemeAssignment)
                        .where(SignalThemeAssignment.cluster_id == cluster.id)
                        .limit(5)
                    )
                    .scalars()
                    .all()
                )
                if not assignments:
                    continue

                signal_ids = [a.signal_id for a in assignments]
                signals = (
                    session.execute(
                        select(RawSignal).where(RawSignal.id.in_(signal_ids))
                    )
                    .scalars()
                    .all()
                )
                signal_texts = [s.raw_text[:300] for s in signals]

                prompt = self._label_prompt_template.format(
                    signals="\n---\n".join(signal_texts)
                )
                label = self._llm.complete(prompt, max_tokens=50).strip()
                if label:
                    cluster.label = label[:255]
                    cluster.updated_at = datetime.utcnow()
                    session.merge(cluster)
                    logger.debug("Cluster %s labeled: %r", cluster.id, label)

            except Exception as exc:
                logger.warning(
                    "Failed to label cluster %s: %s",
                    cluster.id,
                    f"{type(exc).__name__}: {str(exc)[:200]}",
                )

        session.flush()

    @staticmethod
    def _find_nearest(
        embedding: list[float], clusters: list[ThemeCluster]
    ) -> tuple[ThemeCluster, float]:
        """Return the nearest cluster and its cosine distance."""
        best_cluster = clusters[0]
        best_distance = cosine_distance(embedding, clusters[0].centroid_embedding)
        for cluster in clusters[1:]:
            d = cosine_distance(embedding, cluster.centroid_embedding)
            if d < best_distance:
                best_distance = d
                best_cluster = cluster
        return best_cluster, best_distance

    @staticmethod
    def _update_centroid(
        cluster: ThemeCluster, new_embedding: list[float], session: Session
    ) -> None:
        """Update cluster centroid using online running mean (BR-ENC-016)."""
        n = cluster.signal_count
        cluster.centroid_embedding = running_mean_centroid(
            cluster.centroid_embedding, n, new_embedding
        )
        cluster.signal_count = n + 1
        cluster.updated_at = datetime.utcnow()
        session.merge(cluster)

    @staticmethod
    def _create_new_cluster(
        embedding: list[float], session: Session
    ) -> ThemeCluster:
        """Create a new cluster with placeholder label (BR-ENC-017)."""
        cluster_id = uuid.uuid4()
        label = f"Theme-{cluster_id.hex[:6]}"
        cluster = ThemeCluster(
            id=cluster_id,
            label=label,
            centroid_embedding=embedding,
            signal_count=1,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        session.add(cluster)
        session.flush()
        return cluster
