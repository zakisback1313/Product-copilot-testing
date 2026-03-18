"""Unit tests for ThemeClusterer (LC-ENC-04, STR-008)."""

import uuid

import pytest

from enrichment.clustering.cosine import cosine_distance, running_mean_centroid
from enrichment.clustering.theme_clusterer import ThemeClusterer
from enrichment.models import ThemeCluster


@pytest.fixture
def clusterer(mock_llm, db_engine, tmp_path, monkeypatch):
    monkeypatch.setenv("THEME_CLUSTER_DISTANCE_THRESHOLD", "0.3")
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "label_cluster.txt").write_text(
        "Label these: {signals}", encoding="utf-8"
    )
    monkeypatch.setattr(
        "enrichment.clustering.theme_clusterer._PROMPTS_DIR", prompts_dir
    )
    return ThemeClusterer(mock_llm, db_engine)


def test_assign_creates_first_cluster(clusterer, db_session, sample_signal):
    """Creates a new cluster when none exist."""
    embedding = [0.1, 0.2, 0.3, 0.4, 0.5]
    cluster_id = clusterer.assign_or_create(sample_signal.id, embedding, db_session)
    assert cluster_id is not None

    cluster = db_session.get(ThemeCluster, cluster_id)
    assert cluster is not None
    assert cluster.label.startswith("Theme-")  # BR-ENC-017
    assert cluster.signal_count == 1


def test_assign_to_existing_cluster_within_threshold(clusterer, db_session, sample_signal, sample_cluster):
    """Assigns to existing cluster when distance ≤ threshold."""
    # sample_cluster has centroid [0.1, 0.2, 0.3, 0.4, 0.5]
    # Use identical embedding → distance 0.0
    embedding = [0.1, 0.2, 0.3, 0.4, 0.5]
    cluster_id = clusterer.assign_or_create(sample_signal.id, embedding, db_session)
    assert cluster_id == sample_cluster.id


def test_assign_creates_new_cluster_beyond_threshold(clusterer, db_session, sample_signal, sample_cluster):
    """Creates new cluster when distance > threshold (BR-ENC-015)."""
    # Orthogonal vector → distance 1.0
    embedding = [0.0, 0.0, 0.0, 0.0, 1.0]
    # Patch the threshold to something very small
    clusterer._threshold = 0.0001
    cluster_id = clusterer.assign_or_create(sample_signal.id, embedding, db_session)
    assert cluster_id != sample_cluster.id


def test_centroid_updated_on_assignment(clusterer, db_session, sample_signal, sample_cluster):
    """Centroid updated via running mean after assignment (BR-ENC-016)."""
    old_centroid = list(sample_cluster.centroid_embedding)
    old_count = sample_cluster.signal_count
    embedding = [0.1, 0.2, 0.3, 0.4, 0.5]  # same → slight running mean update

    clusterer.assign_or_create(sample_signal.id, embedding, db_session)
    db_session.refresh(sample_cluster)

    assert sample_cluster.signal_count == old_count + 1
    # Centroid should have updated (running mean)
    expected = running_mean_centroid(old_centroid, old_count, embedding)
    for a, b in zip(sample_cluster.centroid_embedding, expected):
        assert abs(a - b) < 1e-9


def test_new_cluster_has_placeholder_label(clusterer, db_session, sample_signal):
    """BR-ENC-017: new clusters get 'Theme-{6-char-hex}' label."""
    cluster_id = clusterer.assign_or_create(
        sample_signal.id, [0.1, 0.2, 0.3, 0.4, 0.5], db_session
    )
    cluster = db_session.get(ThemeCluster, cluster_id)
    assert cluster.label.startswith("Theme-")
    assert len(cluster.label) == len("Theme-") + 6


def test_cosine_distance_identical_vectors():
    a = [1.0, 0.0, 0.0]
    assert cosine_distance(a, a) == pytest.approx(0.0, abs=1e-9)


def test_cosine_distance_orthogonal_vectors():
    a = [1.0, 0.0]
    b = [0.0, 1.0]
    assert cosine_distance(a, b) == pytest.approx(1.0)


def test_running_mean_centroid():
    """BR-ENC-016: online running mean formula."""
    old = [1.0, 0.0]
    n = 2
    new = [0.0, 1.0]
    result = running_mean_centroid(old, n, new)
    assert result == pytest.approx([2 / 3, 1 / 3])
