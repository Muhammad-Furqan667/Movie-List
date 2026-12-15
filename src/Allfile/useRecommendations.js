import { useCallback, useEffect, useMemo, useState } from "react";
import { getForYou, getGenres, getSimilarMovies } from "./api";

const FOR_YOU_DEBOUNCE_MS = 300;
const MAX_RATINGS_SENT = 300;
const MAX_EXCLUDED_SENT = 600;

const idle = { status: "idle", movies: [], error: "", strategy: null };

// Movies similar to the one being viewed ("Recommended Movies" on the details page).
export function useSimilarMovies(imdbID, limit = 8) {
  const [state, setState] = useState(idle);
  const [attempt, setAttempt] = useState(0);

  useEffect(
    function () {
      if (!imdbID) return;
      const controller = new AbortController();
      setState({ ...idle, status: "loading" });

      getSimilarMovies(imdbID, { signal: controller.signal, limit })
        .then((movies) =>
          setState({ ...idle, status: movies.length ? "success" : "empty", movies })
        )
        .catch((err) => {
          if (err.name === "AbortError") return;
          setState({ ...idle, status: "error", error: err.message });
        });

      return () => controller.abort();
    },
    [imdbID, limit, attempt]
  );

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, retry };
}

// Personalised list: favourite genres + the movies the user has rated.
export function useForYou(watched, genres, limit = 10) {
  const [state, setState] = useState({ ...idle, status: "loading" });
  const [attempt, setAttempt] = useState(0);

  const payload = useMemo(() => {
    const rated = watched.filter((m) => m.imdbID && Number(m.userRating) > 0);
    return {
      genres,
      ratings: rated
        .slice(-MAX_RATINGS_SENT)
        .map((m) => ({ imdbID: m.imdbID, rating: Number(m.userRating) })),
      exclude: watched.map((m) => m.imdbID).filter(Boolean).slice(-MAX_EXCLUDED_SENT),
      limit,
    };
  }, [watched, genres, limit]);
  const payloadKey = JSON.stringify(payload);

  useEffect(
    function () {
      const controller = new AbortController();
      setState((s) => ({ ...s, status: "loading", error: "" }));

      const timer = setTimeout(function () {
        getForYou(JSON.parse(payloadKey), { signal: controller.signal })
          .then((data) =>
            setState({
              status: data.movies.length ? "success" : "empty",
              movies: data.movies,
              strategy: data.strategy,
              error: "",
            })
          )
          .catch((err) => {
            if (err.name === "AbortError") return;
            setState({ ...idle, status: "error", error: err.message });
          });
      }, FOR_YOU_DEBOUNCE_MS);

      return function () {
        clearTimeout(timer);
        controller.abort();
      };
    },
    [payloadKey, attempt]
  );

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, ratedCount: payload.ratings.length, retry };
}

// The genre names the recommender knows (used for the "favourite genres" chips).
export function useGenres() {
  const [state, setState] = useState({ status: "loading", genres: [], error: "" });
  const [attempt, setAttempt] = useState(0);

  useEffect(
    function () {
      const controller = new AbortController();
      setState((s) => ({ ...s, status: "loading", error: "" }));
      getGenres({ signal: controller.signal })
        .then((genres) => setState({ status: "success", genres, error: "" }))
        .catch((err) => {
          if (err.name === "AbortError") return;
          setState({ status: "error", genres: [], error: err.message });
        });
      return () => controller.abort();
    },
    [attempt]
  );

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { ...state, retry };
}
