"""Re-measure MATCH_REFERENCE_SCORE after changing block weights or the catalog.

Prints the 75th percentile of the best cosine score over 400 random catalog
movies. Put that number into app/ml/engine.py (MATCH_REFERENCE_SCORE).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ml.engine import Recommender  # noqa: E402


def top1_scores(engine: Recommender, n: int = 400, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    sample = rng.choice(engine.n_movies, size=min(n, engine.n_movies), replace=False)
    return np.array([engine.similar_to_id(engine.imdb_ids[i], 1)[0].score for i in sample])


if __name__ == "__main__":
    engine = Recommender.from_csv(ROOT / "data" / "catalog.csv.gz")
    scores = top1_scores(engine)
    print("top-1 cosine percentiles:",
          {p: round(float(np.percentile(scores, p)), 3) for p in (10, 25, 50, 75, 90, 95)})
    print("MATCH_REFERENCE_SCORE should be about", round(float(np.percentile(scores, 75)), 2))
