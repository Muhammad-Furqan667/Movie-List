import fixtures from "./fixtures/api.json";

export const omdb = fixtures.omdb;
export { fixtures };

export const jsonResponse = (body, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
});

export const errorResponse = (status, code, message = "x") =>
  jsonResponse({ error: { code, message } }, status);

// A fake backend that answers from the captured/generated fixtures.
// `overrides[routeName]` can be a response or a function (url, init, callIndex) => response.
export function installFetch(overrides = {}) {
  const calls = [];
  const counts = {};

  function route(url, init) {
    const [path, queryString = ""] = url.split("?");
    const params = new URLSearchParams(queryString);

    if (path === "/api/omdb/search") {
      const q = (params.get("s") || "").toLowerCase();
      if (q.includes("inception")) return ["search", jsonResponse(omdb.search_inception)];
      if (q.includes("batman")) return ["search", jsonResponse(omdb.search_batman)];
      return ["search", jsonResponse(omdb.search_notfound)];
    }
    if (path.startsWith("/api/omdb/movie/")) {
      const id = decodeURIComponent(path.split("/").pop());
      return [
        "details",
        jsonResponse(omdb.details[id] || { Response: "False", Error: "Incorrect IMDb ID." }),
      ];
    }
    if (path.startsWith("/api/recommendations/similar/")) {
      return ["similar", jsonResponse(fixtures.similar_inception)];
    }
    if (path === "/api/recommendations/for-you") {
      const body = JSON.parse(init.body);
      if (body.ratings.length) return ["forYou", jsonResponse(fixtures.for_you_after_dark_knight)];
      if (body.genres.length) return ["forYou", jsonResponse(fixtures.for_you_science_fiction)];
      return ["forYou", jsonResponse(fixtures.for_you_popular)];
    }
    if (path === "/api/genres") return ["genres", jsonResponse(fixtures.genres)];
    return ["unknown", errorResponse(404, "not_found", `no route for ${url}`)];
  }

  global.fetch = jest.fn(async (url, init = {}) => {
    calls.push({ url, method: init.method || "GET", body: init.body ? JSON.parse(init.body) : null });
    const [name, response] = route(url, init);
    counts[name] = (counts[name] || 0) + 1;
    const override = overrides[name];
    if (override === undefined) return response;
    const custom = typeof override === "function" ? override(url, init, counts[name]) : override;
    // a function may return undefined to mean "answer normally this time"
    return custom === undefined ? response : custom;
  });

  return {
    calls,
    callsTo: (fragment) => calls.filter((c) => c.url.includes(fragment)),
  };
}
