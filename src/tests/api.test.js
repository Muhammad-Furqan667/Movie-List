import {
  ApiError,
  getForYou,
  getGenres,
  getMovieDetails,
  getSimilarMovies,
  searchMovies,
} from "../Allfile/api";
import { errorResponse, installFetch, jsonResponse, omdb } from "./helpers";

test("searchMovies returns the list and the total result count", async () => {
  installFetch();
  const { movies, total } = await searchMovies("inception");
  expect(movies.map((m) => m.Title)).toContain("Inception");
  expect(total).toBe(42);
});

test("searchMovies sends the query through the backend, URL-encoded, with no API key", async () => {
  const net = installFetch();
  await searchMovies("fast & furious").catch(() => {});
  const url = net.calls[0].url;
  expect(url.startsWith("/api/omdb/search?s=fast%20%26%20furious")).toBe(true);
  expect(url.toLowerCase()).not.toContain("apikey");
});

test("searchMovies turns OMDb's 'Response: False' into an error", async () => {
  installFetch();
  await expect(searchMovies("zzzz")).rejects.toThrow("Movie not found!");
});

test("getMovieDetails returns the OMDb record (Actors field included)", async () => {
  installFetch();
  const movie = await getMovieDetails("tt1375666");
  expect(movie.Title).toBe("Inception");
  expect(movie.Actors).toContain("Leonardo DiCaprio");
});

test("getMovieDetails rejects an unknown id", async () => {
  installFetch();
  await expect(getMovieDetails("tt0000000")).rejects.toBeInstanceOf(ApiError);
});

test.each([
  [429, "rate_limited", /limit/i],
  [502, "upstream_auth", /key was rejected/i],
  [502, "upstream_unavailable", /trouble/i],
  [504, "upstream_timeout", /too long/i],
  [503, "omdb_not_configured", /no OMDb API key/i],
])("maps backend error %s %s to a friendly message", async (status, code, pattern) => {
  installFetch({ search: errorResponse(status, code, "raw backend text") });
  const error = await searchMovies("inception").catch((e) => e);
  expect(error).toBeInstanceOf(ApiError);
  expect(error.code).toBe(code);
  expect(error.status).toBe(status);
  expect(error.message).toMatch(pattern);
});

test("an unreachable server gives a clear message", async () => {
  global.fetch = jest.fn().mockRejectedValue(new TypeError("Failed to fetch"));
  const error = await searchMovies("inception").catch((e) => e);
  expect(error.code).toBe("network");
  expect(error.message).toMatch(/can't reach the movie server/i);
});

test("an aborted request surfaces as AbortError, not as a user-facing error", async () => {
  const abort = Object.assign(new Error("aborted"), { name: "AbortError" });
  global.fetch = jest.fn().mockRejectedValue(abort);
  await expect(searchMovies("inception")).rejects.toMatchObject({ name: "AbortError" });
});

test("a non-JSON error page is reported with its HTTP status", async () => {
  global.fetch = jest.fn().mockResolvedValue({
    ok: false,
    status: 500,
    json: async () => {
      throw new SyntaxError("Unexpected token <");
    },
  });
  const error = await searchMovies("inception").catch((e) => e);
  expect(error.message).toMatch(/HTTP 500/);
});

test("getSimilarMovies and getGenres unwrap the backend response", async () => {
  installFetch();
  const movies = await getSimilarMovies("tt1375666", { limit: 8 });
  expect(movies).toHaveLength(8);
  expect(movies[0]).toHaveProperty("matchPercent");
  expect(await getGenres()).toContain("Science Fiction");
});

test("getForYou POSTs genres, ratings and exclusions as JSON", async () => {
  const net = installFetch();
  const payload = {
    genres: ["Drama"],
    ratings: [{ imdbID: "tt0468569", rating: 9 }],
    exclude: ["tt0468569"],
    limit: 10,
  };
  const data = await getForYou(payload);
  expect(net.calls[0]).toMatchObject({ method: "POST", url: "/api/recommendations/for-you", body: payload });
  expect(data.strategy).toBe("personalized");
});

test("sanity: the fixtures hold the real OMDb search sample", () => {
  expect(omdb.search_inception.Search[0].imdbID).toBe("tt1375666");
  expect(jsonResponse({}).ok).toBe(true);
});
