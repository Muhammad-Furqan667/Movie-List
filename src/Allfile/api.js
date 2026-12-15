// All network calls go through the movie backend (backend/app/main.py).
// The OMDb API key lives on that server, never in this bundle.

const BASE = (process.env.REACT_APP_API_BASE_URL || "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, { code = "unknown", status = 0 } = {}) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

const FRIENDLY = {
  rate_limited: "The daily movie search limit has been reached. Please try again later.",
  omdb_not_configured: "The movie server has no OMDb API key yet. Add it to backend/.env.",
  upstream_auth: "The movie server's OMDb key was rejected. Please check backend/.env.",
  upstream_unavailable: "The movie service is having trouble right now. Please try again in a moment.",
  upstream_timeout: "The movie service took too long to answer. Please try again.",
  upstream_bad_response: "The movie service sent an unexpected answer. Please try again.",
  movie_not_found: "We couldn't find that movie.",
};

function messageFor(error, status) {
  if (error && FRIENDLY[error.code]) return FRIENDLY[error.code];
  if (error && error.message) return error.message;
  return `Something went wrong (HTTP ${status}).`;
}

async function request(path, { signal, method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      signal,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(
      "Can't reach the movie server. Make sure it is running, then try again.",
      { code: "network" }
    );
  }

  let data = null;
  try {
    data = await res.json();
  } catch {
    // not JSON; handled below
  }

  if (!res.ok) {
    const error = data && data.error;
    throw new ApiError(messageFor(error, res.status), {
      code: (error && error.code) || `http_${res.status}`,
      status: res.status,
    });
  }
  if (data === null) {
    throw new ApiError("The movie server sent an unreadable answer.", {
      code: "bad_response",
      status: res.status,
    });
  }
  return data;
}

// OMDb answers "not found" with HTTP 200 and Response: "False".
function assertFound(data, fallbackMessage) {
  if (data.Response === "False") {
    throw new ApiError(data.Error || fallbackMessage, { code: "not_found" });
  }
  return data;
}

export async function searchMovies(query, { signal, page = 1 } = {}) {
  const data = assertFound(
    await request(
      `/api/omdb/search?s=${encodeURIComponent(query)}&page=${page}&type=movie`,
      { signal }
    ),
    "Movie not found!"
  );
  return {
    movies: data.Search || [],
    total: Number(data.totalResults) || (data.Search || []).length,
  };
}

export async function getMovieDetails(imdbID, { signal } = {}) {
  return assertFound(
    await request(`/api/omdb/movie/${encodeURIComponent(imdbID)}`, { signal }),
    "Movie details not found."
  );
}

export async function getSimilarMovies(imdbID, { signal, limit = 8 } = {}) {
  const data = await request(
    `/api/recommendations/similar/${encodeURIComponent(imdbID)}?limit=${limit}`,
    { signal }
  );
  return data.movies;
}

export async function getForYou({ genres, ratings, exclude, limit = 10 }, { signal } = {}) {
  return request("/api/recommendations/for-you", {
    method: "POST",
    signal,
    body: { genres, ratings, exclude, limit },
  });
}

export async function getGenres({ signal } = {}) {
  const data = await request("/api/genres", { signal });
  return data.genres;
}
