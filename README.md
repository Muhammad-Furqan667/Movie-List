# usePopcorn: Movie List with ML Recommendations

Search movies, rate the ones you've watched, and get **"Recommended Movies"** on every movie page plus a
personalised **For You** tab. Recommendations come from a content-based machine learning model
(TF-IDF + cosine similarity) that runs in a small Python backend. The OMDb API key lives on that backend,
never in the browser.

## What you can do

| Feature | Where |
|---|---|
| Search movies (OMDb), see "Showing X of Y results" | left panel |
| Movie details: plot, cast, director, rating, runtime | right panel |
| **Recommended Movies** (8 similar movies, poster, year, rating, short description, match %, reason) | bottom of every movie page |
| Rate and keep a watched list (saved in your browser) | right panel, **Watched** tab |
| **For You**: pick favourite genres + use your ratings; falls back to top-rated movies when there is no history | right panel, **For You** tab |

Works on desktop and phones (stacked layout below 960 px).

## Architecture

```mermaid
flowchart LR
    B[Browser: React app<br/>localhost:3000] -- "/api/*" --> A[FastAPI backend<br/>localhost:8000]
    A -- "OMDb key (server side only)" --> O[(OMDb API)]
    A --> M[Recommender<br/>TF-IDF matrix in memory]
    M --- D[(catalog.csv.gz<br/>15,598 movies)]
    B -. "watched list + favourite genres<br/>(localStorage)" .-> B
```

```
Browser (React)  ──/api──▶  FastAPI (backend/app)  ──▶  OMDb   (search, details; key stays here; cached 1 h)
   │                              └──▶  Recommender (NumPy/SciPy, loaded once at startup)
   └─ localStorage: watched movies, favourite genres   (sent with each "For You" request; the server keeps no user data)
```

There are no accounts and no database. Your ratings and genres stay in your browser and are sent only when
you ask for "For You" picks.

## Tech stack

* **Frontend:** React 19, Create React App (react-scripts 5), plain CSS, Jest + React Testing Library
* **Backend:** Python 3.11+ (tested on 3.13), FastAPI, httpx, pandas, NumPy, SciPy (scikit-learn is used only in tests to
  cross-check the hand-written TF-IDF)
* **Data:** OMDb API (search and details), TMDB-derived "The Movies Dataset" (recommendation catalog)
* No paid APIs. No GPU. The model builds in about 2 seconds at startup and answers in a few milliseconds.

## Project layout

```
src/Allfile/          React app (App V3.js is the root component)
  api.js              all network calls + friendly error messages
  Recommendations.js  RecommendedMovies, For You panel, cards, skeletons, genre chips
  useRecommendations.js  hooks (abort, debounce, retry)
src/tests/            frontend tests + fixtures generated from the real backend
backend/app/main.py   API routes
backend/app/omdb_client.py   OMDb proxy: key handling, cache, error mapping
backend/app/ml/       the recommender (tfidf.py, similarity.py, features.py, engine.py)
backend/scripts/      build_catalog.py, calibrate_match.py, export_frontend_fixtures.py
backend/data/catalog.csv.gz   the prepared movie catalog (4.6 MB)
backend/tests/        backend tests (93)
_archive/             an unused duplicate of the old App component, kept for reference
```

## Install and run

You need Node 18 or newer (built and tested on Node 22) and Python 3.11 or newer (tested on 3.13), plus a free OMDb key from <https://www.omdbapi.com/apikey.aspx>.

**1. Backend (terminal 1)**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
# open backend/.env and set OMDB_API_KEY=your_key
python -m uvicorn app.main:app --reload --port 8000
```

Check it: <http://localhost:8000/api/health> should show `"omdbConfigured": true`. Interactive API docs are at
<http://localhost:8000/docs>.

**2. Frontend (terminal 2, project root)**

```bash
npm install
npm start                            # http://localhost:3000
```

`package.json` has `"proxy": "http://localhost:8000"`, so the browser talks to `/api/...` on port 3000 and the dev
server forwards it to the backend.

**3. Production build**

```bash
npm run build
```

Serve `build/` from any static host and set `REACT_APP_API_BASE_URL` (see `.env.example`) to where the backend
runs, then add that site's address to `CORS_ORIGINS` in `backend/.env`.

### Environment variables (`backend/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `OMDB_API_KEY` | (none, required) | your OMDb key; without it search/details return a clear 503 |
| `CORS_ORIGINS` | `http://localhost:3000` | comma-separated browser origins allowed to call the API |
| `OMDB_CACHE_TTL` | `3600` | seconds to cache OMDb answers (saves your daily quota) |
| `OMDB_TIMEOUT` | `8` | seconds before an OMDb call is given up |
| `CATALOG_PATH` | `data/catalog.csv.gz` | which catalog to load |
| `QUALITY_WEIGHT` | `0.05` | how much a well-rated, widely-voted movie is favoured (0 = pure similarity) |

### Rebuilding the catalog (optional)

The prepared catalog is already included. To rebuild it, download
[The Movies Dataset](https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset) from Kaggle, unzip it, then:

```bash
cd backend
python scripts/build_catalog.py --data-dir /path/to/unzipped --min-votes 20
python scripts/calibrate_match.py     # re-measure the match scale if you change weights or the catalog
```

## API

All errors have the same shape: `{"error": {"code": "...", "message": "..."}}`.

| Method and path | What it does |
|---|---|
| `GET /api/health` | status, catalog size, whether an OMDb key is configured |
| `GET /api/genres` | genre names for the "favourite genres" chips |
| `GET /api/omdb/search?s=...&page=1&type=movie` | OMDb search, forwarded with the server-side key |
| `GET /api/omdb/movie/{imdbID}` | OMDb details |
| `GET /api/recommendations/similar/{imdbID}?limit=8` | movies similar to one movie |
| `POST /api/recommendations/for-you` | body: `{genres, ratings:[{imdbID, rating}], exclude, limit}` |

Each recommended movie has: `imdbID, title, year, poster, rating, overview, genres, similarity, matchPercent,
matchLabel, reasons`.

OMDb problems are mapped to readable codes: `rate_limited` (429), `upstream_auth` (502), `upstream_timeout` (504),
`upstream_unavailable` (502), `omdb_not_configured` (503). OMDb's own "Movie not found!" is passed through as a
normal answer, as OMDb sends it.

## How the recommendations work

OMDb has no "similar movies" feature, so the app uses a catalog of 15,598 movies with plot text, keywords,
genres, director and cast. For every movie the model builds a **vector** (a long list of numbers, one per word
or name). Two movies are similar when their vectors point in the same direction.

### 1. Turning a movie into a vector (TF-IDF)

Each movie is split into five **blocks** of words: plot (overview + tagline), TMDB keywords, genres, director,
top 5 cast. Each block gets its own TF-IDF vector:

```
tf(t, d)  = 1 + ln(count of t in d)           (0 if t is absent: repeats help, with diminishing returns)
idf(t)    = ln((1 + N) / (1 + df(t))) + 1      (N = number of movies, df = movies containing t)
weight    = tf × idf                           (common words like "man" count little; rare words like "subconsciousness" count a lot)
```

Then the vector is **normalised** to length 1: divide by its *magnitude* `‖v‖ = √(v₁² + v₂² + …)`.
This is the same formula as scikit-learn's `TfidfVectorizer(sublinear_tf=True, smooth_idf=True)`; a test
checks that the hand-written version in `backend/app/ml/tfidf.py` gives identical numbers.

The five blocks are multiplied by importance weights and placed side by side in one long vector:

| Block | Weight | Why |
|---|---|---|
| plot words | 1.0 | main signal |
| keywords | 1.0 | strong, human-curated themes |
| director | 0.6 | same director usually means similar style |
| genres | 0.5 | lowered from 1.0: at 1.0, generic same-genre films crowded out the specific matches |
| top cast | 0.5 | a weaker signal |

Stacking all movies gives a matrix **X** of size 15,598 × about 38,000, stored sparse (most entries are zero).

### 2. Comparing two movies (dot product and cosine)

```
dot product    a · b  = a₁b₁ + a₂b₂ + …
magnitude      ‖a‖    = √(a · a)
cosine         cos(a, b) = (a · b) / (‖a‖ ‖b‖)         → 0 (nothing in common) … 1 (identical)
```

Because every row of X already has length 1, the cosine is just the dot product. To score **all** movies
against one movie `q`, the code does a single sparse matrix-vector product, `scores = X · q`, then takes the
top results (`backend/app/ml/similarity.py`). It never scores one movie at a time in a loop.

### 3. What you see

* **Recommended Movies:** the top 8 by `cosine + 0.05 × quality`, where `quality` is a 0-1 score from TMDB's
  vote average and vote count (a Bayesian weighted rating). The small quality term stops an obscure film that only shares
  two rare keywords from outranking a well-known, clearly related one.
* **Match %:** the cosine rescaled so it reads well: `round(100 × score / 0.33)`, capped at 99. 0.33 is the 75th
  percentile of the *best* match over 400 random catalog movies, so a typical best match shows around 80% and a typical
  fifth match around 60%. It is a relative strength indicator, not a probability. Labels: 75+ "Great match", 50+ "Good
  match", otherwise "Worth a look".
* **Reasons:** "Same director", "Also stars", "Similar themes" (only keywords shared by fewer than about 5% of movies),
  "Shared genres".
* **For You:** your ratings become a taste vector: `profile = Σ wᵢ · vᵢ` over rated movies, where
  `wᵢ = clamp((rating − 5.5) / 4.5, −1, 1)` (above 5.5 pulls towards a movie, below pushes away). Movies are ranked by
  cosine to the profile. Favourite genres add a bonus of up to `0.3`, scaled by quality, for movies that match all
  chosen genres. Movies you already added are never suggested.
* **No history (fallback):** genres only → well-rated popular movies in those genres; nothing at all → top-rated
  movies. The panel text says which of the three you are looking at.
* **Movies not in the catalog** (anything newer than mid-2017 or very obscure): the backend fetches the plot, genres,
  director and cast from OMDb and projects that movie into the same vector space, so recommendations still work. This
  needs the OMDb key.

## Dataset

The catalog comes from Kaggle's **The Movies Dataset** (movies up to July 2017). Plot, keyword, cast and crew data
in it were collected from the TMDB API, and posters shown on recommendation cards load from TMDB's image server. This
product uses the TMDB API but is not endorsed or certified by TMDB. Movies are matched to OMDb through their IMDb id.

Cleaning (`backend/scripts/build_catalog.py`): corrupted rows, adult titles, unreleased titles, invalid IMDb ids and
movies without a plot are dropped; movies with fewer than 20 votes are dropped (too little data to trust); duplicates
are removed. 45,466 raw rows → 15,598 movies.

**Licence:** sources disagree about the dataset's licence (some list it as public domain, others as CC BY 4.0), and
this was not checked on Kaggle itself. Check the licence and TMDB's terms before using this commercially.

## Tests

```bash
cd backend && python -m pytest -q      # 93 backend tests
npm test                               # 51 frontend tests (CI=true npm test for a single run)
```

What exists and what it covers:

* **Backend (93):** the vector maths (dot product, magnitude, cosine), TF-IDF against scikit-learn and a hand
  calculation, text preprocessing, relevance on the real catalog (Toy Story → Toy Story 2/3, The Dark Knight → Batman
  Begins / The Dark Knight Rises, Finding Nemo → Finding Dory, The Godfather → Part II), ratings and genres changing
  results, fallbacks, cold-start from OMDb data, every API route, validation, error mapping, caching, and that the key
  never appears in responses or logs. OMDb is faked from **real responses captured from omdbapi.com**.
* **Frontend (51):** search and debounce, details (cast shown, N/A poster, N/A runtime/rating), recommendation
  skeleton → cards → click, error + retry, empty state, For You (no history, genres, ratings), watched add/remove,
  keyboard handling, and the API error messages. Fetch is mocked; the recommendation fixtures were generated by running the
  real backend (`backend/scripts/export_frontend_fixtures.py`), not written by hand.
* **End-to-end (manual script, headless Chrome, desktop 1440×900 and phone 390×844):** the real backend plus the
  built app, searching, opening a movie, recommendations, rating, For You, genres surviving a reload, no horizontal
  scroll, no console errors. 34 checks passed.

**Not tested, so please do this yourself:**

* The live OMDb API **through the backend**. The sandbox where this was built could not reach omdbapi.com from the
  server, so the backend ran against a local stand-in that serves real captured OMDb responses. Real OMDb behaviour was
  checked separately from a browser (search, details, invalid key, not found, page 2). The **daily request limit
  response was never triggered**; the code handles it from OMDb's documented message.
* Real poster images in the end-to-end run (they were replaced by a placeholder there). Poster URLs from both OMDb and
  TMDB were confirmed to load in a normal browser.
* Real phones, Safari and Firefox. Only Chrome was used.
* Recommendation quality is judged by hand on a small set of well-known movies (the relevance tests), not measured with
  user data. There is no offline accuracy score because there is no ground truth for "similar".

## Security notes

* The OMDb key is read from `backend/.env` and is **not in the frontend bundle**. The `.env` files are git-ignored.
* **Rotate the key that used to be in this app's source.** The original code had it hard-coded in three files, so
  anyone who saw the repository or the deployed JavaScript could read it. It was removed here, but it stays in your old
  git history. Get a new key from OMDb and put it only in `backend/.env`.
* The backend only allows GET/POST from the origins listed in `CORS_ORIGINS`, validates every input (IMDb id format,
  limits on list sizes), and hides OMDb's raw errors behind friendly ones.
* There is no login: anyone who can reach the backend can use your OMDb quota. Put it behind your own rate limiting
  before exposing it publicly.

## Known limitations

* Recommendations are **content-based**: they find movies with similar text, cast and genres. They do not know what
  other people liked, and they can't guess a mood change. Obscure films that share rare keywords can still appear low
  on the list.
* The catalog stops at July 2017. Newer movies work through the OMDb lookup but are never *recommended*.
* The star rating on cards is TMDB's; the one on the details page is IMDb's (from OMDb). They are different scales of
  opinion. The tooltip on the card says so.
* `npm audit` reports 97 issues (5 critical). All are inside `react-scripts` (Create React App), the build tool, which
  is deprecated. None are in the code that ships to the browser. Don't run `npm audit fix --force`: it breaks the
  project. The proper fix is moving to Vite, which is a separate task.
* If `npm start` fails with `options.allowedHosts[0] should be a non-empty string`, your machine has no network
  address that CRA can detect (common in containers). Start it with `DANGEROUSLY_DISABLE_HOST_CHECK=true npm start`.

## What changed from the original app

Original behaviour was kept. Fixes made along the way: the API key moved to the backend; the cast always showed
"Starring undefined" (OMDb's field is `Actors`, the code read `Actor`); missing posters, runtimes and ratings ("N/A")
no longer break the page or turn averages into `NaN`; search waits for a pause in typing and cancels old requests
(results from an older search can no longer overwrite newer ones); an error state with **Try again**; pressing Enter on
a button no longer clears the search box; list keys, accessible names, star-rating keyboard support; a responsive
layout (the original had no mobile styles); an undefined CSS variable; unused code and the dead `App V2.js`
(moved to `_archive/`); React upgraded to 19.3.1.

Movie data © their owners. OMDb: <https://www.omdbapi.com/>. This product uses the TMDB API but is not endorsed or certified by TMDB.
