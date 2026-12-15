"""Build the cleaned movie catalog used by the recommender.

Input  : the Kaggle "The Movies Dataset" files
         movies_metadata.csv, keywords.csv, credits.csv
Output : backend/data/catalog.csv.gz  (one row per movie, flat text columns)

Usage:
    python scripts/build_catalog.py --data-dir /path/to/the-movies-dataset
    python scripts/build_catalog.py --data-dir ... --min-votes 20 --out data/catalog.csv.gz

The raw CSV files store lists as Python-literal strings, for example
"[{'id': 16, 'name': 'Animation'}]". They are parsed here once, so the API
server only has to read one small file at start-up.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

import pandas as pd

SEP = "|"
IMDB_ID = re.compile(r"^tt\d{7,9}$")
MAX_CAST = 5

OUTPUT_COLUMNS = [
    "imdb_id",
    "tmdb_id",
    "title",
    "year",
    "genres",
    "keywords",
    "director",
    "cast",
    "overview",
    "tagline",
    "poster_path",
    "vote_average",
    "vote_count",
    "popularity",
    "runtime",
    "original_language",
]


def parse_list(value) -> list:
    """Parse a stringified Python list; return [] for anything malformed."""
    if not isinstance(value, str) or not value.strip():
        return []
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError, MemoryError):
        return []
    return parsed if isinstance(parsed, list) else []


def names(items, limit: int | None = None) -> str:
    out = []
    for item in items:
        if isinstance(item, dict) and item.get("name"):
            out.append(str(item["name"]).replace(SEP, " ").strip())
        if limit and len(out) >= limit:
            break
    return SEP.join(n for n in out if n)


def top_cast(cast_value) -> str:
    cast = [c for c in parse_list(cast_value) if isinstance(c, dict)]
    cast.sort(key=lambda c: c.get("order", 10**6))
    return names(cast, MAX_CAST)


def directors(crew_value) -> str:
    crew = [c for c in parse_list(crew_value) if isinstance(c, dict)]
    return names([c for c in crew if c.get("job") == "Director"], 2)


def load_movies(data_dir: Path, min_votes: int) -> pd.DataFrame:
    movies = pd.read_csv(data_dir / "movies_metadata.csv", low_memory=False)
    report = {"raw rows": len(movies)}

    # Three rows in the public file are shifted/corrupted (their id is a date).
    movies = movies[movies["id"].astype(str).str.fullmatch(r"\d+")].copy()
    report["after dropping corrupted rows"] = len(movies)

    movies["tmdb_id"] = movies["id"].astype(int)
    for col in ("vote_count", "vote_average", "popularity", "runtime"):
        movies[col] = pd.to_numeric(movies[col], errors="coerce")

    movies = movies[movies["adult"].astype(str) == "False"]
    movies = movies[movies["status"] == "Released"]
    movies = movies[movies["imdb_id"].astype(str).str.fullmatch(IMDB_ID)]
    movies = movies[movies["title"].fillna("").str.strip() != ""]
    movies = movies[movies["overview"].fillna("").str.strip() != ""]
    report["released, non-adult, valid imdb_id, has overview"] = len(movies)

    movies = movies[movies["vote_count"].fillna(0) >= min_votes]
    report[f"vote_count >= {min_votes}"] = len(movies)

    # Duplicates: keep the entry with the most votes.
    movies = movies.sort_values("vote_count", ascending=False)
    movies = movies.drop_duplicates("tmdb_id").drop_duplicates("imdb_id")
    report["after de-duplication"] = len(movies)

    for key, value in report.items():
        print(f"  {key:<55} {value:>7}")
    return movies


def build(data_dir: Path, min_votes: int) -> pd.DataFrame:
    print("Cleaning movies_metadata.csv")
    movies = load_movies(data_dir, min_votes)
    ids = set(movies["tmdb_id"])

    print("Reading keywords.csv")
    kw = pd.read_csv(data_dir / "keywords.csv")
    kw = kw[kw["id"].astype(str).str.fullmatch(r"\d+")]
    kw["tmdb_id"] = kw["id"].astype(int)
    kw = kw[kw["tmdb_id"].isin(ids)].drop_duplicates("tmdb_id")
    kw["keywords"] = kw["keywords"].map(lambda v: names(parse_list(v)))

    print("Reading credits.csv")
    cr = pd.read_csv(data_dir / "credits.csv")
    cr = cr[cr["id"].astype(str).str.fullmatch(r"\d+")]
    cr["tmdb_id"] = cr["id"].astype(int)
    cr = cr[cr["tmdb_id"].isin(ids)].drop_duplicates("tmdb_id")
    cr["cast"] = cr["cast"].map(top_cast)
    cr["director"] = cr["crew"].map(directors)

    df = movies.merge(kw[["tmdb_id", "keywords"]], on="tmdb_id", how="left")
    df = df.merge(cr[["tmdb_id", "cast", "director"]], on="tmdb_id", how="left")

    df["genres"] = df["genres"].map(lambda v: names(parse_list(v)))
    df["year"] = pd.to_datetime(df["release_date"], errors="coerce").dt.year
    df["year"] = df["year"].astype("Int64")
    for col in ("keywords", "cast", "director", "tagline", "poster_path"):
        df[col] = df[col].fillna("")
    df["overview"] = df["overview"].str.strip()
    df["title"] = df["title"].str.strip()

    df = df.sort_values("vote_count", ascending=False).reset_index(drop=True)
    return df[OUTPUT_COLUMNS]


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--data-dir", required=True, type=Path,
                        help="folder with movies_metadata.csv, keywords.csv, credits.csv")
    parser.add_argument("--min-votes", type=int, default=20,
                        help="drop movies with fewer TMDB votes (default 20)")
    parser.add_argument("--out", type=Path, default=here / "data" / "catalog.csv.gz")
    args = parser.parse_args(argv)

    for name in ("movies_metadata.csv", "keywords.csv", "credits.csv"):
        if not (args.data_dir / name).is_file():
            print(f"Missing {name} in {args.data_dir}", file=sys.stderr)
            return 1

    df = build(args.data_dir, args.min_votes)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False, compression="gzip")
    size_mb = args.out.stat().st_size / 1e6
    print(f"\nWrote {len(df)} movies to {args.out} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
