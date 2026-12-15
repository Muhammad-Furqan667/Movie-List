"""TF-IDF vectoriser written from scratch with NumPy and SciPy.

Every document becomes a *vector* with one coordinate per vocabulary term.
Stacking the vectors of all N documents gives a sparse *matrix* X of shape
(N documents x V terms).

For a term t in a document d:

    tf(t, d)  = 1 + ln(count of t in d)           (sub-linear term frequency)
    idf(t)    = ln((1 + N) / (1 + df(t))) + 1     (smoothed inverse doc. frequency)
    w(t, d)   = tf(t, d) * idf(t)
    x_d       = w(., d) / ||w(., d)||_2           (unit length)

Multiplying the tf matrix by diag(idf) is a matrix multiplication; dividing each
row by its magnitude is the L2 normalisation done in ``similarity.py``.

These are the same formulas as scikit-learn's ``TfidfVectorizer(sublinear_tf=True,
smooth_idf=True, norm="l2")``; ``tests/test_tfidf.py`` checks that the two agree.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence

import numpy as np
from scipy import sparse

from .similarity import l2_normalize_rows


class TfidfVectorizer:
    def __init__(self, min_df: int = 1, max_features: int | None = None,
                 sublinear_tf: bool = True):
        self.min_df = min_df
        self.max_features = max_features
        self.sublinear_tf = sublinear_tf
        self.vocabulary_: dict[str, int] = {}
        self.idf_: np.ndarray = np.zeros(0)
        self.n_docs_ = 0

    # ------------------------------------------------------------------ fit
    def fit(self, docs: Sequence[Sequence[str]]) -> "TfidfVectorizer":
        n_docs = len(docs)
        df: Counter[str] = Counter()
        for doc in docs:
            df.update(set(doc))

        terms = [t for t, count in df.items() if count >= self.min_df]
        if self.max_features is not None and len(terms) > self.max_features:
            terms.sort(key=lambda t: (-df[t], t))
            terms = terms[: self.max_features]
        terms.sort()

        self.vocabulary_ = {term: i for i, term in enumerate(terms)}
        doc_freq = np.array([df[t] for t in terms], dtype=np.float64)
        self.idf_ = np.log((1.0 + n_docs) / (1.0 + doc_freq)) + 1.0
        self.n_docs_ = n_docs
        return self

    # ------------------------------------------------------------ transform
    def transform(self, docs: Sequence[Sequence[str]]) -> sparse.csr_matrix:
        """Return the (len(docs) x V) matrix of unit-length TF-IDF row vectors.

        Terms that were not seen during ``fit`` are ignored, which is what lets
        a brand-new movie be projected into the existing feature space.
        """
        vocab = self.vocabulary_
        indptr, indices, data = [0], [], []
        for doc in docs:
            counts = Counter(t for t in doc if t in vocab)
            for term, count in counts.items():
                indices.append(vocab[term])
                data.append(1.0 + math.log(count) if self.sublinear_tf else float(count))
            indptr.append(len(indices))

        shape = (len(docs), len(vocab))
        tf = sparse.csr_matrix(
            (np.asarray(data, dtype=np.float64),
             np.asarray(indices, dtype=np.int32),
             np.asarray(indptr, dtype=np.int64)),
            shape=shape,
        )
        tf.sort_indices()
        tfidf = tf @ sparse.diags(self.idf_) if len(vocab) else tf  # tf-matrix x diag(idf)
        return l2_normalize_rows(sparse.csr_matrix(tfidf))

    def fit_transform(self, docs: Sequence[Sequence[str]]) -> sparse.csr_matrix:
        return self.fit(docs).transform(docs)
