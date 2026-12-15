import { render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../Allfile/App V3";
import { errorResponse, fixtures, installFetch, jsonResponse } from "./helpers";

beforeEach(() => {
  localStorage.clear();
  document.title = "usePopcorn";
});

function deferred() {
  let resolve;
  const promise = new Promise((r) => (resolve = r));
  return { promise, resolve };
}

async function search(user, text) {
  await user.type(screen.getByRole("textbox", { name: /search movies/i }), text);
}

// Click a movie in the search results (left box), then wait for its details page.
async function openMovie(user, title) {
  await waitFor(() => expect(document.querySelector(".list-movies")).toBeInTheDocument());
  const results = within(document.querySelector(".list-movies"));
  await user.click(await results.findByRole("heading", { level: 3, name: title }));
  return screen.findByRole("heading", { level: 2, name: title });
}

const watchedKey = () => JSON.parse(localStorage.getItem("watched") || "[]");

// --------------------------------------------------------------------- search
describe("search", () => {
  test("shows results and how many exist in total", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    expect(await screen.findByRole("heading", { level: 3, name: "Inception" })).toBeInTheDocument();
    expect(screen.getByText(/Madness Inception/)).toBeInTheDocument();
    expect(screen.getByText(/Showing/).textContent).toBe("Showing 5 of 42 results");
  });

  test("waits for a pause in typing: one request for one search, none under 3 characters", async () => {
    const net = installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "in");
    await new Promise((r) => setTimeout(r, 450));
    expect(net.callsTo("/api/omdb/search")).toHaveLength(0);

    await search(user, "ception");
    await screen.findByRole("heading", { level: 3, name: "Inception" });
    const calls = net.callsTo("/api/omdb/search");
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toContain("s=inception");
  });

  test("shows a message when nothing is found", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "zzzzzz");
    expect(await screen.findByRole("alert")).toHaveTextContent("Movie not found!");
  });

  test("shows the friendly rate-limit message from the backend", async () => {
    installFetch({ search: errorResponse(429, "rate_limited") });
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    expect(await screen.findByRole("alert")).toHaveTextContent(/daily movie search limit/i);
  });

  test("a movie without a poster shows a placeholder instead of a broken image", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await screen.findByRole("heading", { level: 3, name: "Madness Inception" });
    expect(screen.getByRole("img", { name: "No poster available for Madness Inception" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Inception poster" })).toBeInTheDocument();
  });
});

// -------------------------------------------------------------- movie details
describe("movie details", () => {
  test("shows the cast (Actors field), director and plot", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    expect(await screen.findByText(/Starring Leonardo DiCaprio/)).toBeInTheDocument();
    expect(screen.getByText(/Directed By Christopher Nolan/)).toBeInTheDocument();
    expect(document.title).toBe("Movie | Inception");
  });

  test("Escape closes the details and goes back to the tabs", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("heading", { level: 2, name: "Inception" })).not.toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Watched" })).toBeInTheDocument();
  });

  test("a failed details request shows an error and can be retried", async () => {
    installFetch({
      details: (url, init, n) => (n === 1 ? errorResponse(504, "upstream_timeout") : undefined),
    });
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await user.click(await screen.findByRole("heading", { level: 3, name: "Inception" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/too long/i);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { level: 2, name: "Inception" })).toBeInTheDocument();
  });

  test("N/A fields do not break the page (no poster, no runtime, no rating)", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Madness Inception");
    const details = within(document.querySelector(".details"));
    expect(details.getByRole("img", { name: "No poster available for Madness Inception" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rate 5 out of 10" }));
    await user.click(screen.getByRole("button", { name: "+ Add to List" }));
    const saved = watchedKey()[0];
    expect(saved).toMatchObject({ imdbID: "tt29258696", runtime: null, imdbRating: null, userRating: 5 });
    const watchedPanel = within(document.querySelector("#panel-watched"));
    const row = watchedPanel.getByRole("heading", { level: 3, name: "Madness Inception" }).closest("li");
    expect(within(row).getAllByText("N/A")).toHaveLength(2);
  });
});

// ----------------------------------------------------------- recommendations
describe("Recommended Movies on the details page", () => {
  test("shows skeletons while loading, then cards with match info", async () => {
    const gate = deferred();
    installFetch({ similar: () => gate.promise });
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");

    expect(await screen.findByRole("heading", { level: 3, name: "Recommended Movies" })).toBeInTheDocument();
    expect(screen.getByTestId("rec-skeleton")).toBeInTheDocument();

    gate.resolve(jsonResponse(fixtures.similar_inception));
    const memento = await screen.findByRole("button", { name: "Memento (2000)" });
    expect(screen.queryByTestId("rec-skeleton")).not.toBeInTheDocument();
    const first = fixtures.similar_inception.movies[0];
    expect(within(memento).getByText(`${first.matchPercent}% match · ${first.matchLabel}`)).toBeInTheDocument();
    expect(within(memento).getByText(/Same director: Christopher Nolan/)).toBeInTheDocument();
    expect(within(memento).getByText("⭐", { exact: false }).parentElement).toHaveTextContent("8.1");
    expect(screen.getAllByRole("button", { name: /\(\d{4}\)$/ })).toHaveLength(8);
  });

  test("clicking a recommendation opens that movie and loads its own recommendations", async () => {
    const net = installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    await user.click(await screen.findByRole("button", { name: "The Dark Knight (2008)" }));
    expect(await screen.findByRole("heading", { level: 2, name: "The Dark Knight" })).toBeInTheDocument();
    await waitFor(() =>
      expect(net.callsTo("/api/recommendations/similar/tt0468569")).toHaveLength(1)
    );
    expect(net.callsTo("/api/omdb/movie/tt0468569")).toHaveLength(1);
  });

  test("the rating picked for one movie does not leak into the next", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    await user.click(screen.getByRole("button", { name: "Rate 8 out of 10" }));
    expect(screen.getByRole("button", { name: "+ Add to List" })).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "The Dark Knight (2008)" }));
    await screen.findByRole("heading", { level: 2, name: "The Dark Knight" });
    expect(screen.queryByRole("button", { name: "+ Add to List" })).not.toBeInTheDocument();
  });

  test("an error shows a message and a Try again button that works", async () => {
    installFetch({
      similar: (url, init, n) => (n === 1 ? errorResponse(502, "upstream_unavailable") : undefined),
    });
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    expect(await screen.findByRole("alert")).toHaveTextContent(/having trouble/i);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: "Memento (2000)" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  test("an empty answer shows an empty state", async () => {
    installFetch({ similar: jsonResponse({ movies: [] }) });
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    expect(await screen.findByText(/don't have similar movies for this title yet/i)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------- watched list
describe("watched list", () => {
  test("rate, add, see the summary, then remove", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    await user.click(screen.getByRole("button", { name: "Rate 8 out of 10" }));
    await user.click(screen.getByRole("button", { name: "+ Add to List" }));

    expect(screen.getByText("1 movies")).toBeInTheDocument();
    expect(screen.getByText("148 min")).toBeInTheDocument();
    expect(watchedKey()).toHaveLength(1);
    expect(watchedKey()[0]).toMatchObject({
      imdbID: "tt1375666",
      title: "Inception",
      userRating: 8,
      runtime: 148,
      imdbRating: 8.8,
      genres: ["Adventure", "Sci-Fi", "Thriller"],
    });

    await user.click(screen.getByRole("button", { name: "Remove Inception" }));
    expect(screen.getByText("0 movies")).toBeInTheDocument();
    expect(watchedKey()).toHaveLength(0);
  });

  test("an already-watched movie shows your rating instead of the stars", async () => {
    localStorage.setItem(
      "watched",
      JSON.stringify([{ imdbID: "tt1375666", title: "Inception", poster: "N/A", imdbRating: 8.8, runtime: 148, userRating: 9 }])
    );
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await openMovie(user, "Inception");
    expect(screen.getByText(/You rated this movie 9/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Rate 9 out of 10" })).not.toBeInTheDocument();
  });
});

// ----------------------------------------------------------------- For You
describe("For You tab", () => {
  test("with no history it shows top rated movies", async () => {
    const net = installFetch();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("tab", { name: "For You" }));
    expect(await screen.findByRole("button", { name: /The Shawshank Redemption/ })).toBeInTheDocument();
    expect(screen.getByText(/Top rated movies/)).toBeInTheDocument();
    const call = net.callsTo("/api/recommendations/for-you").pop();
    expect(call.body).toMatchObject({ genres: [], ratings: [], exclude: [] });
  });

  test("picking favourite genres re-ranks and is remembered", async () => {
    const net = installFetch();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("tab", { name: "For You" }));
    const chip = await screen.findByRole("button", { name: "Science Fiction" });
    expect(chip).toHaveAttribute("aria-pressed", "false");
    await user.click(chip);

    expect(screen.getByRole("button", { name: "Science Fiction" })).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByText(/Popular movies in your favourite genres/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Interstellar/ })).toBeInTheDocument();
    expect(net.callsTo("/api/recommendations/for-you").pop().body.genres).toEqual(["Science Fiction"]);
    expect(JSON.parse(localStorage.getItem("favouriteGenres"))).toEqual(["Science Fiction"]);

    await user.click(screen.getByRole("button", { name: "Science Fiction" }));
    expect(JSON.parse(localStorage.getItem("favouriteGenres"))).toEqual([]);
  });

  test("rated movies are sent to the backend and drive personalised picks", async () => {
    localStorage.setItem(
      "watched",
      JSON.stringify([
        { imdbID: "tt0468569", title: "The Dark Knight", poster: "N/A", imdbRating: 9, runtime: 152, userRating: 10 },
      ])
    );
    const net = installFetch();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("tab", { name: "For You" }));
    expect(await screen.findByText(/Picked for you, based on 1 movie you rated/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /The Dark Knight Rises/ })).toBeInTheDocument();
    const body = net.callsTo("/api/recommendations/for-you").pop().body;
    expect(body.ratings).toEqual([{ imdbID: "tt0468569", rating: 10 }]);
    expect(body.exclude).toEqual(["tt0468569"]);
  });

  test("a failed request shows an error with Try again", async () => {
    installFetch({
      forYou: (url, init, n) => (n === 1 ? errorResponse(502, "upstream_unavailable") : undefined),
    });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("tab", { name: "For You" }));
    const alert = await screen.findByRole("alert");
    await user.click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("button", { name: /The Shawshank Redemption/ })).toBeInTheDocument();
  });

  test("clicking a pick opens its details", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("tab", { name: "For You" }));
    await user.click(await screen.findByRole("button", { name: /The Dark Knight \(2008\)/ }));
    expect(await screen.findByRole("heading", { level: 2, name: "The Dark Knight" })).toBeInTheDocument();
  });

  test("the tabs are exposed as a tablist and switch back to Watched", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    expect(screen.getByRole("tablist", { name: "Your movies" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Watched" })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("tab", { name: "For You" }));
    expect(screen.getByRole("tab", { name: "For You" })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("tab", { name: "Watched" }));
    expect(screen.getByText("Movies you watched")).toBeInTheDocument();
  });
});

// ------------------------------------------------------------ keyboard
describe("Enter key shortcut", () => {
  test("Enter on a focused button does not clear the search box", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await screen.findByRole("heading", { level: 3, name: "Inception" });
    await user.click(screen.getByRole("tab", { name: "For You" }));
    await user.keyboard("{Enter}");
    expect(screen.getByRole("textbox", { name: /search movies/i })).toHaveValue("inception");
  });

  test("Enter elsewhere on the page focuses and clears the search box", async () => {
    installFetch();
    const user = userEvent.setup();
    render(<App />);
    await search(user, "inception");
    await screen.findByRole("heading", { level: 3, name: "Inception" });
    document.activeElement.blur();
    await user.keyboard("{Enter}");
    const box = screen.getByRole("textbox", { name: /search movies/i });
    expect(box).toHaveValue("");
    expect(box).toHaveFocus();
  });
});
