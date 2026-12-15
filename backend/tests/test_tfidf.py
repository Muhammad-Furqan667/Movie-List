"""TF-IDF from scratch must agree with scikit-learn and with a hand calculation."""

import math

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer as SkTfidf

from app.ml.tfidf import TfidfVectorizer

DOCS = [
    ["toy", "story", "toy", "woody", "buzz"],
    ["dark", "knight", "batman", "joker", "gotham"],
    ["batman", "begins", "gotham", "bruce"],
    ["toy", "friendship", "woody"],
    [],
]


def test_matches_scikit_learn():
    ours = TfidfVectorizer(min_df=1).fit_transform(DOCS).toarray()
    sk = SkTfidf(analyzer=lambda doc: doc, sublinear_tf=True, smooth_idf=True, norm="l2")
    theirs = sk.fit_transform(DOCS).toarray()
    assert ours.shape == theirs.shape
    assert np.allclose(ours, theirs)


def test_hand_calculated_example():
    docs = [["a", "b", "b"], ["b", "c"]]
    v = TfidfVectorizer().fit(docs)
    n = 2
    idf = {t: math.log((1 + n) / (1 + df)) + 1 for t, df in {"a": 1, "b": 2, "c": 1}.items()}
    # document 0: tf(a)=1, tf(b)=1+ln2
    raw = np.array([1 * idf["a"], (1 + math.log(2)) * idf["b"], 0.0])
    expected = raw / np.linalg.norm(raw)
    assert np.allclose(v.transform([docs[0]]).toarray()[0], expected)
    assert list(v.vocabulary_) == ["a", "b", "c"]


def test_rows_are_unit_length_except_empty_documents():
    X = TfidfVectorizer().fit_transform(DOCS).toarray()
    norms = np.linalg.norm(X, axis=1)
    assert np.allclose(norms[:4], 1.0)
    assert norms[4] == 0.0


def test_rare_terms_weigh_more_than_common_ones():
    v = TfidfVectorizer().fit(DOCS)
    assert v.idf_[v.vocabulary_["joker"]] > v.idf_[v.vocabulary_["toy"]]


def test_unseen_terms_are_ignored_when_transforming_new_documents():
    v = TfidfVectorizer().fit(DOCS)
    row = v.transform([["batman", "never-seen-before-term"]]).toarray()[0]
    assert np.linalg.norm(row) == pytest.approx(1.0)
    assert row[v.vocabulary_["batman"]] == pytest.approx(1.0)


def test_min_df_drops_rare_terms():
    v = TfidfVectorizer(min_df=2).fit(DOCS)
    assert set(v.vocabulary_) == {"toy", "batman", "gotham", "woody"}


def test_all_unknown_document_becomes_zero_vector():
    v = TfidfVectorizer().fit(DOCS)
    assert v.transform([["zzz"]]).toarray().sum() == 0


def test_empty_vocabulary_does_not_crash():
    v = TfidfVectorizer(min_df=5).fit(DOCS)
    X = v.transform(DOCS)
    assert X.shape == (5, 0)
