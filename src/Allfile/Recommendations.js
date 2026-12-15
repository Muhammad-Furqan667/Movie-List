import { useSimilarMovies, useForYou, useGenres } from "./useRecommendations";
import { ErrorMessage, Poster } from "./ui";

// ---------------------------------------------------------------- building blocks
function RecommendationCard({ movie, onSelectMovie }) {
  const reasons = movie.reasons.slice(0, 2).join(" · ");
  return (
    <li>
      <button
        type="button"
        className="rec-card"
        onClick={() => onSelectMovie(movie.imdbID)}
        aria-label={`${movie.title}${movie.year ? ` (${movie.year})` : ""}`}
      >
        <Poster src={movie.poster} title={movie.title} className="rec-poster" />
        <span className="rec-body">
          <span className="rec-title">{movie.title}</span>
          <span className="rec-meta">
            {movie.year && (
              <span>
                <span aria-hidden="true">🗓</span> {movie.year}
              </span>
            )}
            {movie.rating != null && (
              <span title="Average rating from the recommendation dataset (TMDB)">
                <span aria-hidden="true">⭐</span> {movie.rating}
              </span>
            )}
          </span>
          {movie.overview && <span className="rec-desc">{movie.overview}</span>}
          {movie.matchPercent != null && (
            <span className="rec-match">
              <span className="rec-bar" aria-hidden="true">
                <span style={{ width: `${movie.matchPercent}%` }} />
              </span>
              <span>
                {movie.matchPercent}% match · {movie.matchLabel}
              </span>
            </span>
          )}
          {reasons && <span className="rec-reasons">{reasons}</span>}
        </span>
      </button>
    </li>
  );
}

function RecommendationSkeleton({ count = 5 }) {
  return (
    <ul className="rec-list" aria-hidden="true" data-testid="rec-skeleton">
      {Array.from({ length: count }, (_, i) => (
        <li key={i} className="rec-card rec-card-skeleton">
          <span className="skeleton rec-poster" />
          <span className="rec-body">
            <span className="skeleton skeleton-line skeleton-title" />
            <span className="skeleton skeleton-line" />
            <span className="skeleton skeleton-line skeleton-short" />
          </span>
        </li>
      ))}
    </ul>
  );
}

function RecommendationList({ movies, onSelectMovie }) {
  return (
    <ul className="rec-list">
      {movies.map((movie) => (
        <RecommendationCard key={movie.imdbID} movie={movie} onSelectMovie={onSelectMovie} />
      ))}
    </ul>
  );
}

function RecommendationResults({ state, onSelectMovie, emptyText }) {
  if (state.status === "loading" || state.status === "idle") return <RecommendationSkeleton />;
  if (state.status === "error") return <ErrorMessage message={state.error} onRetry={state.retry} />;
  if (state.status === "empty") return <p className="rec-empty">{emptyText}</p>;
  return <RecommendationList movies={state.movies} onSelectMovie={onSelectMovie} />;
}

// ------------------------------------------------- A: "Recommended Movies" (details page)
export function RecommendedMovies({ imdbID, onSelectMovie }) {
  const state = useSimilarMovies(imdbID, 8);
  return (
    <section className="recommended" aria-label="Recommended movies">
      <h3>Recommended Movies</h3>
      <p className="rec-subtitle">Movies with a similar story, cast or style</p>
      <RecommendationResults
        state={state}
        onSelectMovie={onSelectMovie}
        emptyText="We don't have similar movies for this title yet."
      />
    </section>
  );
}

// ------------------------------------------------- B: "For You" tab
function GenrePicker({ selected, onChange }) {
  const { status, genres, error, retry } = useGenres();

  function toggle(genre) {
    onChange(selected.includes(genre) ? selected.filter((g) => g !== genre) : [...selected, genre]);
  }

  return (
    <div className="genre-picker">
      <h3>Your favourite genres</h3>
      {status === "loading" && <p className="rec-subtitle">Loading genres...</p>}
      {status === "error" && <ErrorMessage message={error} onRetry={retry} />}
      {status === "success" && (
        <div className="chips" role="group" aria-label="Favourite genres">
          {genres.map((genre) => (
            <button
              key={genre}
              type="button"
              className={selected.includes(genre) ? "chip chip-active" : "chip"}
              aria-pressed={selected.includes(genre)}
              onClick={() => toggle(genre)}
            >
              {genre}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function describeStrategy(strategy, ratedCount, genreCount) {
  if (strategy === "personalized") {
    const parts = [`${ratedCount} movie${ratedCount === 1 ? "" : "s"} you rated`];
    if (genreCount) parts.push(`${genreCount} favourite genre${genreCount === 1 ? "" : "s"}`);
    return `Picked for you, based on ${parts.join(" and ")}.`;
  }
  if (strategy === "genres_popular") {
    return "Popular movies in your favourite genres. Rate a few movies you've watched to make this more personal.";
  }
  return "Top rated movies. Pick your favourite genres or rate movies you've watched to get picks made for you.";
}

export function ForYouPanel({ watched, genres, onGenresChange, onSelectMovie }) {
  const state = useForYou(watched, genres, 10);
  return (
    <div className="for-you" role="tabpanel" id="panel-for-you" aria-labelledby="tab-for-you">
      <GenrePicker selected={genres} onChange={onGenresChange} />
      <section className="recommended" aria-label="Recommended for you">
        <h3>Recommended for you</h3>
        {state.status === "success" && (
          <p className="rec-subtitle">
            {describeStrategy(state.strategy, state.ratedCount, genres.length)}
          </p>
        )}
        <RecommendationResults
          state={state}
          onSelectMovie={onSelectMovie}
          emptyText="Nothing to recommend yet. Try picking a few more genres."
        />
      </section>
    </div>
  );
}
