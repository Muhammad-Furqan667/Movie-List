"""The vector maths: dot product, magnitude, cosine, matrices."""

import numpy as np
import pytest
from scipy import sparse
from sklearn.metrics.pairwise import cosine_similarity

from app.ml.similarity import (
    cosine,
    cosine_scores,
    dot,
    l2_normalize_rows,
    magnitude,
    similarity_matrix,
    top_k_indices,
)


def test_dot_product_by_hand():
    assert dot([1, 2, 3], [4, 5, 6]) == 1 * 4 + 2 * 5 + 3 * 6 == 32


def test_dot_rejects_different_shapes():
    with pytest.raises(ValueError):
        dot([1, 2], [1, 2, 3])


def test_magnitude_of_3_4_is_5():
    assert magnitude([3, 4]) == pytest.approx(5.0)


@pytest.mark.parametrize("a,b,expected", [
    ([1, 0], [1, 0], 1.0),            # same direction
    ([1, 0], [0, 1], 0.0),            # nothing in common
    ([1, 0], [-1, 0], -1.0),          # opposite
    ([1, 2, 3], [2, 4, 6], 1.0),      # same direction, different length
    ([0, 0], [1, 1], 0.0),            # zero vector never divides by zero
])
def test_cosine_known_values(a, b, expected):
    assert cosine(a, b) == pytest.approx(expected)


def test_cosine_45_degrees():
    assert cosine([1, 0], [1, 1]) == pytest.approx(np.sqrt(2) / 2)


def test_l2_normalize_rows_gives_unit_rows_and_keeps_zero_rows():
    m = sparse.csr_matrix(np.array([[3.0, 4.0], [0.0, 0.0], [0.0, 2.0]]))
    n = l2_normalize_rows(m).toarray()
    assert np.linalg.norm(n[0]) == pytest.approx(1.0)
    assert np.all(n[1] == 0)
    assert np.linalg.norm(n[2]) == pytest.approx(1.0)


def test_sparse_matrix_product_equals_pairwise_cosines():
    rng = np.random.default_rng(1)
    dense = rng.random((12, 30)) * (rng.random((12, 30)) > 0.6)
    dense[3] = 0.0   # one empty document
    X = l2_normalize_rows(sparse.csr_matrix(dense))
    ours = similarity_matrix(X)
    theirs = cosine_similarity(dense)
    assert np.allclose(ours, theirs)


def test_cosine_scores_matches_scalar_definition():
    rng = np.random.default_rng(2)
    dense = rng.random((20, 15)) * (rng.random((20, 15)) > 0.5) + 1e-9
    X = l2_normalize_rows(sparse.csr_matrix(dense))
    query = rng.random(15)
    scores = cosine_scores(X, sparse.csr_matrix(query))
    expected = [cosine(dense[i], query) for i in range(20)]
    assert np.allclose(scores, expected)


def test_top_k_orders_best_first_and_skips_excluded():
    scores = np.array([0.1, 0.9, 0.5, 0.7, 0.3])
    assert top_k_indices(scores, 3).tolist() == [1, 3, 2]
    assert top_k_indices(scores, 3, exclude={1}).tolist() == [3, 2, 4]


def test_top_k_handles_k_larger_than_n_and_zero():
    scores = np.array([0.2, 0.4])
    assert top_k_indices(scores, 10).tolist() == [1, 0]
    assert top_k_indices(scores, 0).size == 0
    assert top_k_indices(scores, 5, exclude={0, 1}).size == 0
