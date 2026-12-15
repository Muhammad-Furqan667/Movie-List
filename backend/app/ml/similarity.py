"""Vector maths behind the recommendations.

Everything here is plain NumPy / SciPy so each formula can be read (and tested)
on its own.

    dot product        a . b      = sum_i a_i * b_i
    magnitude (norm)   ||a||      = sqrt(a . a)
    cosine similarity  cos(a, b)  = (a . b) / (||a|| * ||b||)

Cosine similarity measures the *angle* between two vectors: 1 means they point
the same way (very similar), 0 means they share nothing. Because it divides by
the lengths, a long overview does not beat a short one just for being longer.

Speed trick: if every row of the movie matrix X is already scaled to length 1,
then ||x_i|| = 1 and the cosine of query q against *all* movies is a single
matrix multiplication:

    scores = X @ q        (shape: N movies x 1)

so no division is needed per movie.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
from scipy import sparse


# ----------------------------------------------------------- dense reference
def dot(a, b) -> float:
    """Dot product: multiply matching coordinates and add them up."""
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError(f"vectors must have the same shape, got {a.shape} and {b.shape}")
    return float(np.sum(a * b))


def magnitude(a) -> float:
    """Euclidean length of a vector: sqrt of its dot product with itself."""
    return float(np.sqrt(dot(a, a)))


def cosine(a, b) -> float:
    """cos(angle between a and b); 0.0 if either vector is all zeros."""
    denominator = magnitude(a) * magnitude(b)
    if denominator == 0.0:
        return 0.0
    return dot(a, b) / denominator


# ------------------------------------------------------------ sparse version
def l2_normalize_rows(matrix: sparse.spmatrix) -> sparse.csr_matrix:
    """Scale every row to length 1 (rows that are all zeros stay zero)."""
    matrix = sparse.csr_matrix(matrix, dtype=np.float64)
    squared = np.asarray(matrix.multiply(matrix).sum(axis=1)).ravel()
    norms = np.sqrt(squared)
    inverse = np.divide(1.0, norms, out=np.zeros_like(norms), where=norms > 0)
    return sparse.csr_matrix(sparse.diags(inverse) @ matrix)


def l2_normalize(vector: sparse.spmatrix) -> sparse.csr_matrix:
    """Normalise a single 1 x d row vector."""
    return l2_normalize_rows(vector)


def cosine_scores(unit_rows: sparse.csr_matrix, query: sparse.spmatrix) -> np.ndarray:
    """Cosine of ``query`` against every row of ``unit_rows`` (rows must be unit length).

    The query itself is normalised here, so callers may pass a raw weighted sum.
    """
    q = l2_normalize(query)
    return np.asarray((unit_rows @ q.T).todense()).ravel()


def similarity_matrix(unit_rows: sparse.csr_matrix) -> np.ndarray:
    """Full N x N cosine matrix = X @ X.T. Only practical for small N (tests, demos)."""
    return np.asarray((unit_rows @ unit_rows.T).todense())


def top_k_indices(scores: np.ndarray, k: int, exclude: Iterable[int] = ()) -> np.ndarray:
    """Indices of the k highest scores (best first), skipping ``exclude``."""
    scores = np.array(scores, dtype=np.float64, copy=True)
    for index in exclude:
        if 0 <= index < scores.size:
            scores[index] = -np.inf
    k = max(0, min(k, int(np.isfinite(scores).sum())))
    if k == 0:
        return np.empty(0, dtype=np.int64)
    candidates = np.argpartition(-scores, k - 1)[:k]
    return candidates[np.argsort(-scores[candidates], kind="stable")]
