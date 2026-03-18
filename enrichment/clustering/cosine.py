"""
Pure-Python cosine distance and centroid utilities for theme clustering (COMP-09).
No numpy dependency for PoC — trades speed for simplicity.
"""

import math


def cosine_distance(a: list[float], b: list[float]) -> float:
    """
    Compute cosine distance between two vectors: 1 - cosine_similarity(a, b).
    Returns 1.0 if either vector is a zero vector (maximally dissimilar).
    """
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 1.0
    return 1.0 - (dot / (norm_a * norm_b))


def running_mean_centroid(
    old_centroid: list[float], n: int, new_embedding: list[float]
) -> list[float]:
    """
    Update centroid using an online running mean (BR-ENC-016).
    new_centroid = (old_centroid * n + new_embedding) / (n + 1)

    This keeps the centroid current without storing all embeddings.
    """
    return [(c * n + e) / (n + 1) for c, e in zip(old_centroid, new_embedding)]
