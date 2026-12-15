import { useState, useEffect } from "react";
import { searchMovies } from "./api";

const MIN_QUERY_LENGTH = 3;
const DEBOUNCE_MS = 350;

export function useMovies(query) {
  const [movies, setMovies] = useState([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(
    function () {
      const text = query.trim();
      if (text.length < MIN_QUERY_LENGTH) {
        setMovies([]);
        setTotal(0);
        setError("");
        setIsLoading(false);
        return;
      }

      const controller = new AbortController();
      setIsLoading(true);
      setError("");

      // Wait until the user pauses typing so one search = one API call.
      const timer = setTimeout(async function () {
        try {
          const result = await searchMovies(text, { signal: controller.signal });
          setMovies(result.movies);
          setTotal(result.total);
        } catch (err) {
          if (err.name === "AbortError") return;
          setMovies([]);
          setTotal(0);
          setError(err.message);
        } finally {
          if (!controller.signal.aborted) setIsLoading(false);
        }
      }, DEBOUNCE_MS);

      return function () {
        clearTimeout(timer);
        controller.abort();
      };
    },
    [query]
  );

  return { movies, total, isLoading, error };
}
