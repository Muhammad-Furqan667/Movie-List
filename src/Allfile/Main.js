import { useState, useRef, useEffect } from "react";
import StarRating from "./starRatting";
import { useKey } from "./useKey";
import { getMovieDetails } from "./api";
import { Loader, ErrorMessage, Poster } from "./ui";
import { RecommendedMovies } from "./Recommendations";
import { orNull, parseRating, parseRuntime } from "./utils";

//////////////////////////////
export function Main({ children }) {
  return <main className="main">{children}</main>;
}
/////////////
export function Box({ children }) {
  const [isOpen, setIsOpen] = useState(true);
  return (
    <div className="box">
      <button
        className="btn-toggle"
        aria-label={isOpen ? "Collapse panel" : "Expand panel"}
        onClick={() => setIsOpen((open) => !open)}
      >
        {isOpen ? "–" : "+"}
      </button>
      {isOpen && children}
    </div>
  );
}
export function MovieList({ movies, onSelectMovie }) {
  return (
    <ul className="list list-movies">
      {movies?.map((movie) => (
        <Movie movie={movie} key={movie.imdbID} onSelectMovie={onSelectMovie} />
      ))}
    </ul>
  );
}

function Movie({ movie, onSelectMovie }) {
  return (
    <li onClick={() => onSelectMovie(movie.imdbID)}>
      <Poster src={movie.Poster} title={movie.Title} />
      <h3>{movie.Title}</h3>
      <div>
        <p>
          <span>🗓</span>
          <span>{movie.Year}</span>
        </p>
      </div>
    </li>
  );
}

// `key={selectedID}` in the parent makes React start a fresh MovieDetails for each
// movie, so the previous movie's rating and loading state can never leak into the next.
export function MovieDetails({
  selectedID,
  onCloseMovie,
  onSelectMovie,
  onAddWatched,
  watched,
}) {
  const [movie, setMovie] = useState({});
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [userRating, setUserRating] = useState("");

  const countRef = useRef(0);
  const rootRef = useRef(null);

  useEffect(
    function () {
      if (userRating) countRef.current += 1;
    },
    [userRating]
  );

  const isWatched = watched.map((movie) => movie.imdbID).includes(selectedID);
  const watchedUserrating = watched.find(
    (movie) => movie.imdbID === selectedID
  )?.userRating;

  const {
    Title: title,
    Poster: poster,
    Year: year,
    Runtime: runtime,
    imdbRating,
    Plot: plot,
    Released: released,
    Actors: actors,
    Director: director,
    Genre: genre,
  } = movie;

  function handleAdd() {
    const newWatchedMovie = {
      imdbID: selectedID,
      title,
      year,
      poster,
      imdbRating: parseRating(imdbRating),
      runtime: parseRuntime(runtime),
      genres: orNull(genre) ? genre.split(",").map((g) => g.trim()) : [],
      userRating,
      countRatingDecision: countRef.current,
    };
    onAddWatched(newWatchedMovie);
    onCloseMovie();
  }

  useKey("Escape", onCloseMovie);

  // Bring the new movie into view: the panel scrolls on desktop, the page on mobile.
  useEffect(function () {
    const root = rootRef.current;
    if (!root) return;
    root.closest(".box")?.scrollTo?.({ top: 0 });
    root.scrollIntoView?.({ block: "nearest" });
  }, []);

  useEffect(
    function () {
      const controller = new AbortController();
      setIsLoading(true);
      setError("");
      getMovieDetails(selectedID, { signal: controller.signal })
        .then((data) => {
          setMovie(data);
          setIsLoading(false);
        })
        .catch((err) => {
          if (err.name === "AbortError") return;
          setError(err.message);
          setIsLoading(false);
        });
      return () => controller.abort();
    },
    [selectedID, attempt]
  );

  useEffect(
    function () {
      if (!title) return;
      document.title = `Movie | ${title}`;

      return function () {
        document.title = "usePopcorn";
      };
    },
    [title]
  );

  return (
    <div ref={rootRef}>
      <div className="details">
        {isLoading ? (
          <Loader />
        ) : error ? (
          <>
            <button className="btn-back" onClick={onCloseMovie} aria-label="Back">
              &larr;
            </button>
            <ErrorMessage message={error} onRetry={() => setAttempt((n) => n + 1)} />
          </>
        ) : (
          <>
            <header>
              <button className="btn-back" onClick={onCloseMovie} aria-label="Back">
                &larr;
              </button>
              <Poster src={poster} title={title} />
              <div className="details-overview">
                <h2>{title}</h2>
                <p>
                  {released} &bull; {runtime}
                </p>
                <p>{genre}</p>
                <p>
                  <span>⭐</span>
                  {imdbRating} IMDB rating
                </p>
              </div>
            </header>

            <section>
              <div className="rating">
                {!isWatched ? (
                  <>
                    <StarRating
                      maxRating={10}
                      size={24}
                      movieRate={setUserRating}
                    />
                    {userRating && (
                      <button className="btn-add" onClick={handleAdd}>
                        + Add to List
                      </button>
                    )}
                  </>
                ) : (
                  <p>
                    You rated this movie {watchedUserrating} <span>⭐</span>
                  </p>
                )}
              </div>
              <p>
                <em>{plot}</em>
              </p>
              <p>Starring {actors}</p>
              <p>Directed By {director}</p>
            </section>
          </>
        )}
      </div>
      {!isLoading && !error && (
        <RecommendedMovies imdbID={selectedID} onSelectMovie={onSelectMovie} />
      )}
    </div>
  );
}
